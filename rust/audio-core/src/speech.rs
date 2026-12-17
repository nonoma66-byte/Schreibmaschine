//! Feature `speech`: Patentfreie Audio-Dekodierung (`symphonia`), Resampling (`rubato`),
//! Sprach-DSP, neuronale Rauschunterdrückung (`nnnoiseless`) und Single-Pass-Pausenerkennung.

use std::fs::File;
use std::path::Path;

use hound::{SampleFormat, WavReader, WavSpec, WavWriter};
use nnnoiseless::DenoiseState;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use rubato::{FftFixedIn, Resampler};
use symphonia::core::audio::SampleBuffer;
use symphonia::core::codecs::{DecoderOptions, CODEC_TYPE_NULL};
use symphonia::core::errors::Error as SymphoniaError;
use symphonia::core::formats::FormatOptions;
use symphonia::core::io::MediaSourceStream;
use symphonia::core::meta::MetadataOptions;
use symphonia::core::probe::Hint;

use crate::dsp::{f32_to_i16, i16_to_f32, rms_db, soft_limit, SpeechDspChain};

const TARGET_SR: usize = 16_000;
const RNNOISE_SR: usize = 48_000;
const RNNOISE_FRAME: usize = DenoiseState::FRAME_SIZE; // 480 Samples = 10 ms bei 48 kHz
const SILENCE_WIN_SAMPLES_16K: usize = 320; // 20 ms bei 16 kHz

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FilterMode {
    Off,
    Soft,
    Strong,
}

impl FilterMode {
    pub fn parse(mode: &str) -> Result<Self, String> {
        match mode.trim().to_ascii_lowercase().as_str() {
            "off" | "" => Ok(Self::Off),
            "soft" => Ok(Self::Soft),
            "strong" => Ok(Self::Strong),
            other => Err(format!(
                "Unbekannter Audio-Filtermodus '{other}' (erlaubt: 'off', 'soft', 'strong')."
            )),
        }
    }
}

/// Streaming-Wrapper für `nnnoiseless` auf 16-kHz-Mono-Audio (intern 16 kHz -> 48 kHz -> 16 kHz).
struct RnNoiseStream16k {
    state: Box<DenoiseState<'static>>,
    up: FftFixedIn<f32>,
    down: FftFixedIn<f32>,
    in_buf: Vec<f32>,
    up_chunk: usize,
    buf_48k_in: Vec<f32>,
    buf_48k_out: Vec<f32>,
    down_chunk: usize,
}

impl RnNoiseStream16k {
    fn new() -> Result<Self, String> {
        let up_chunk = 320; // 20 ms bei 16 kHz -> exakt 960 Samples (2 * 480) bei 48 kHz
        let down_chunk = 960;
        let up = FftFixedIn::<f32>::new(TARGET_SR, RNNOISE_SR, up_chunk, 2, 1)
            .map_err(|e| format!("RNNoise-Upsampler-Fehler: {e}"))?;
        let down = FftFixedIn::<f32>::new(RNNOISE_SR, TARGET_SR, down_chunk, 2, 1)
            .map_err(|e| format!("RNNoise-Downsampler-Fehler: {e}"))?;
        Ok(Self {
            state: DenoiseState::new(),
            up,
            down,
            in_buf: Vec::with_capacity(up_chunk * 2),
            up_chunk,
            buf_48k_in: Vec::with_capacity(down_chunk * 2),
            buf_48k_out: Vec::with_capacity(down_chunk * 2),
            down_chunk,
        })
    }

    fn push(&mut self, samples_16k: &[f32], out: &mut Vec<f32>) -> Result<(), String> {
        self.in_buf.extend_from_slice(samples_16k);
        while self.in_buf.len() >= self.up_chunk {
            let chunk: Vec<f32> = self.in_buf.drain(..self.up_chunk).collect();
            let up_out = self
                .up
                .process(&[chunk], None)
                .map_err(|e| format!("RNNoise-Upsampling fehlgeschlagen: {e}"))?;
            self.buf_48k_in.extend_from_slice(&up_out[0]);
            self.drain_48k(out)?;
        }
        Ok(())
    }

    fn flush(&mut self, out: &mut Vec<f32>) -> Result<(), String> {
        if !self.in_buf.is_empty() {
            let rem = self.in_buf.len();
            let mut padded = std::mem::take(&mut self.in_buf);
            padded.resize(self.up_chunk, 0.0);
            let up_out = self
                .up
                .process(&[padded], None)
                .map_err(|e| format!("RNNoise-Flush-Upsampling fehlgeschlagen: {e}"))?;
            self.buf_48k_in.extend_from_slice(&up_out[0]);
            // Ein zusätzlicher Null-Chunk schiebt Filter-Latenz sauber durch
            let zeros = vec![0.0f32; self.up_chunk];
            if let Ok(extra) = self.up.process(&[zeros], None) {
                self.buf_48k_in.extend_from_slice(&extra[0]);
            }
            let before = out.len();
            self.drain_48k(out)?;
            // Auf ungefähre Restlänge begrenzen (nicht künstlich extrem verlängern)
            let max_keep = before + rem + 160;
            if out.len() > max_keep {
                out.truncate(max_keep);
            }
        }
        Ok(())
    }

    fn drain_48k(&mut self, out: &mut Vec<f32>) -> Result<(), String> {
        let mut frame_in = [0.0f32; RNNOISE_FRAME];
        let mut frame_out = [0.0f32; RNNOISE_FRAME];
        while self.buf_48k_in.len() >= RNNOISE_FRAME {
            for (dst, src) in frame_in
                .iter_mut()
                .zip(self.buf_48k_in.drain(..RNNOISE_FRAME))
            {
                // nnnoiseless erwartet Werte im i16-Amplitudenbereich (-32768..32767)
                *dst = src * 32768.0;
            }
            let _vad = self.state.process_frame(&mut frame_out, &frame_in);
            for &s in &frame_out {
                self.buf_48k_out.push(soft_limit(s / 32768.0));
            }
        }

        while self.buf_48k_out.len() >= self.down_chunk {
            let chunk: Vec<f32> = self.buf_48k_out.drain(..self.down_chunk).collect();
            let down_out = self
                .down
                .process(&[chunk], None)
                .map_err(|e| format!("RNNoise-Downsampling fehlgeschlagen: {e}"))?;
            out.extend_from_slice(&down_out[0]);
        }
        Ok(())
    }
}

/// Kombiniert optionales Resampling (src_sr -> 16 kHz) im Streaming-Betrieb.
struct MonoResamplerTo16k {
    resampler: Option<FftFixedIn<f32>>,
    in_chunk: usize,
    in_buf: Vec<f32>,
}

impl MonoResamplerTo16k {
    fn new(src_sr: u32) -> Result<Self, String> {
        if src_sr == TARGET_SR as u32 {
            return Ok(Self {
                resampler: None,
                in_chunk: 0,
                in_buf: Vec::new(),
            });
        }
        let in_chunk = 1024;
        let resampler = FftFixedIn::<f32>::new(src_sr as usize, TARGET_SR, in_chunk, 2, 1)
            .map_err(|e| format!("Resampler ({src_sr} Hz -> 16000 Hz) fehlgeschlagen: {e}"))?;
        Ok(Self {
            resampler: Some(resampler),
            in_chunk,
            in_buf: Vec::with_capacity(in_chunk * 2),
        })
    }

    fn push(&mut self, mono: &[f32], out_16k: &mut Vec<f32>) -> Result<(), String> {
        let Some(resampler) = self.resampler.as_mut() else {
            out_16k.extend_from_slice(mono);
            return Ok(());
        };
        self.in_buf.extend_from_slice(mono);
        while self.in_buf.len() >= self.in_chunk {
            let chunk: Vec<f32> = self.in_buf.drain(..self.in_chunk).collect();
            let res = resampler
                .process(&[chunk], None)
                .map_err(|e| format!("Resampling-Fehler: {e}"))?;
            out_16k.extend_from_slice(&res[0]);
        }
        Ok(())
    }

    fn flush(&mut self, out_16k: &mut Vec<f32>) -> Result<(), String> {
        let Some(resampler) = self.resampler.as_mut() else {
            return Ok(());
        };
        if !self.in_buf.is_empty() {
            let rem_in = self.in_buf.len();
            let mut padded = std::mem::take(&mut self.in_buf);
            padded.resize(self.in_chunk, 0.0);
            let res = resampler
                .process(&[padded], None)
                .map_err(|e| format!("Resampling-Flush-Fehler: {e}"))?;
            // Proportional zur echten Restlänge abschneiden
            let keep = ((rem_in as f64 / self.in_chunk as f64) * res[0].len() as f64).ceil()
                as usize;
            out_16k.extend_from_slice(&res[0][..keep.min(res[0].len())]);
        }
        Ok(())
    }
}

/// Streaming-Pausenerkennung in 20-ms-RMS-Fenstern + optionales Kürzen überlanger Stille.
struct SilenceTracker {
    sample_rate: usize,
    win_samples: usize,
    silence_db: f32,
    min_silence_windows: usize,
    trim_long_silence: bool,
    trim_trigger_windows: usize,
    trim_keep_windows: usize,
    win_buf: Vec<f32>,
    in_silence: bool,
    silence_start_sample: u64,
    silence_windows_total: usize,
    silence_windows_written: usize,
    written_samples: u64,
    midpoints_sec: Vec<f64>,
}

impl SilenceTracker {
    fn new(
        sample_rate: usize,
        silence_db: f32,
        min_silence_sec: f64,
        trim_long_silence: bool,
    ) -> Self {
        let win_samples = ((sample_rate as f64) * 0.020).round().max(1.0) as usize;
        let min_silence_windows = ((min_silence_sec.max(0.02) / 0.020).ceil() as usize).max(1);
        // Überlange Stille (> 1,5 s = 75 Fenster) auf 0,4 s (= 20 Fenster) kürzen
        let trim_trigger_windows = 75;
        let trim_keep_windows = 20;
        Self {
            sample_rate,
            win_samples,
            silence_db,
            min_silence_windows,
            trim_long_silence,
            trim_trigger_windows,
            trim_keep_windows,
            win_buf: Vec::with_capacity(win_samples * 2),
            in_silence: false,
            silence_start_sample: 0,
            silence_windows_total: 0,
            silence_windows_written: 0,
            written_samples: 0,
            midpoints_sec: Vec::new(),
        }
    }

    fn process_window<F>(&mut self, win: &[f32], mut write_sample: F) -> Result<(), String>
    where
        F: FnMut(f32) -> Result<(), String>,
    {
        let db = rms_db(win);
        let is_silent = db < self.silence_db;

        if is_silent {
            if !self.in_silence {
                self.in_silence = true;
                self.silence_start_sample = self.written_samples;
                self.silence_windows_total = 0;
                self.silence_windows_written = 0;
            }
            self.silence_windows_total += 1;

            let should_write = if self.trim_long_silence {
                self.silence_windows_written < self.trim_keep_windows
                    || self.silence_windows_total <= self.trim_trigger_windows
                        && self.silence_windows_written < self.trim_keep_windows
            } else {
                true
            };

            // Bei trim_long_silence: erste 0,4 s schreiben, danach weitere Stille weglassen
            let write_now = if self.trim_long_silence {
                self.silence_windows_total <= self.trim_keep_windows
            } else {
                should_write
            };

            if write_now {
                for &s in win {
                    write_sample(s)?;
                }
                self.written_samples += win.len() as u64;
                self.silence_windows_written += 1;
            }
        } else {
            if self.in_silence {
                self.close_silence_segment();
            }
            for &s in win {
                write_sample(s)?;
            }
            self.written_samples += win.len() as u64;
        }
        Ok(())
    }

    fn close_silence_segment(&mut self) {
        if self.in_silence && self.silence_windows_total >= self.min_silence_windows {
            let end_sample = self.written_samples;
            if end_sample > self.silence_start_sample {
                let mid_sample = (self.silence_start_sample as f64 + end_sample as f64) * 0.5;
                self.midpoints_sec
                    .push(mid_sample / (self.sample_rate as f64));
            }
        }
        self.in_silence = false;
        self.silence_windows_total = 0;
        self.silence_windows_written = 0;
    }

    fn push<F>(&mut self, samples: &[f32], mut write_sample: F) -> Result<(), String>
    where
        F: FnMut(f32) -> Result<(), String>,
    {
        self.win_buf.extend_from_slice(samples);
        while self.win_buf.len() >= self.win_samples {
            let win: Vec<f32> = self.win_buf.drain(..self.win_samples).collect();
            self.process_window(&win, &mut write_sample)?;
        }
        Ok(())
    }

    fn finish<F>(&mut self, mut write_sample: F) -> Result<(f64, Vec<f64>), String>
    where
        F: FnMut(f32) -> Result<(), String>,
    {
        if !self.win_buf.is_empty() {
            let rem = std::mem::take(&mut self.win_buf);
            if !self.in_silence || !self.trim_long_silence {
                for &s in &rem {
                    write_sample(s)?;
                }
                self.written_samples += rem.len() as u64;
            }
        }
        self.close_silence_segment();
        let dur_sec = (self.written_samples as f64) / (self.sample_rate as f64);
        Ok((dur_sec, std::mem::take(&mut self.midpoints_sec)))
    }
}

/// Filtert rohe 16-Bit-Signed-Little-Endian-Mono-PCM-Bytes direkt im RAM.
pub fn clean_pcm16_impl(pcm_bytes: &[u8], mode: FilterMode, sample_rate: u32) -> Result<Vec<u8>, String> {
    if pcm_bytes.len() % 2 != 0 {
        return Err("PCM16-Bytes müssen eine gerade Byte-Anzahl besitzen.".to_string());
    }
    if sample_rate < 8000 {
        return Err(format!("Ungültige Samplerate: {sample_rate} Hz (min. 8000 Hz)."));
    }
    if pcm_bytes.is_empty() || mode == FilterMode::Off {
        return Ok(pcm_bytes.to_vec());
    }

    let n_samples = pcm_bytes.len() / 2;
    let mut samples = Vec::with_capacity(n_samples);
    for chunk in pcm_bytes.chunks_exact(2) {
        let s = i16::from_le_bytes([chunk[0], chunk[1]]);
        samples.push(i16_to_f32(s));
    }

    let mut dsp = SpeechDspChain::new(sample_rate);
    dsp.process_in_place(&mut samples);

    if mode == FilterMode::Strong {
        if sample_rate == TARGET_SR as u32 {
            let mut rn = RnNoiseStream16k::new()?;
            let mut denoised = Vec::with_capacity(samples.len());
            rn.push(&samples, &mut denoised)?;
            rn.flush(&mut denoised)?;
            // Exakte Länge für konsistente Live-Puffer beibehalten
            if denoised.len() > samples.len() {
                denoised.truncate(samples.len());
            } else if denoised.len() < samples.len() {
                denoised.resize(samples.len(), 0.0);
            }
            samples = denoised;
        } else {
            // Für abweichende Samplerates: auf 16 kHz resampeln, RNNoise anwenden, zurück resampeln
            let mut to16 = MonoResamplerTo16k::new(sample_rate)?;
            let mut buf16 = Vec::new();
            to16.push(&samples, &mut buf16)?;
            to16.flush(&mut buf16)?;

            let mut rn = RnNoiseStream16k::new()?;
            let mut denoised16 = Vec::with_capacity(buf16.len());
            rn.push(&buf16, &mut denoised16)?;
            rn.flush(&mut denoised16)?;

            let mut back = FftFixedIn::<f32>::new(TARGET_SR, sample_rate as usize, 320, 2, 1)
                .map_err(|e| format!("Rück-Resampler fehlgeschlagen: {e}"))?;
            let mut out = Vec::with_capacity(samples.len());
            let mut idx = 0;
            while idx + 320 <= denoised16.len() {
                let res = back
                    .process(&[denoised16[idx..idx + 320].to_vec()], None)
                    .map_err(|e| format!("Rück-Resampling fehlgeschlagen: {e}"))?;
                out.extend_from_slice(&res[0]);
                idx += 320;
            }
            if out.len() > samples.len() {
                out.truncate(samples.len());
            } else if out.len() < samples.len() {
                out.resize(samples.len(), 0.0);
            }
            samples = out;
        }
    }

    let mut out_bytes = Vec::with_capacity(pcm_bytes.len());
    for s in samples {
        let q = f32_to_i16(s);
        out_bytes.extend_from_slice(&q.to_le_bytes());
    }
    Ok(out_bytes)
}

/// Single-Pass-Streaming: Dekodiert patentfreie Formate via `symphonia`, mischt auf Mono,
/// resampelt auf 16 kHz, filtert nach `mode`, schreibt 16-Bit-WAV und liefert `(duration_sec, silence_midpoints_sec)`.
pub fn prepare_wav_and_silences_impl(
    in_path: &Path,
    out_wav_path: &Path,
    mode: FilterMode,
    silence_db: f32,
    min_silence_sec: f64,
    trim_long_silence: bool,
) -> Result<(f64, Vec<f64>), String> {
    let file = File::open(in_path)
        .map_err(|e| format!("Audiodatei konnte nicht geöffnet werden ({}): {e}", in_path.display()))?;
    let mss = MediaSourceStream::new(Box::new(file), Default::default());

    let mut hint = Hint::new();
    if let Some(ext) = in_path.extension().and_then(|s| s.to_str()) {
        hint.with_extension(ext);
    }

    let probed = symphonia::default::get_probe()
        .format(&hint, mss, &FormatOptions::default(), &MetadataOptions::default())
        .map_err(|e| format!("Format wird von audio_core nicht unterstützt: {e}"))?;

    let mut format = probed.format;
    let track = format
        .tracks()
        .iter()
        .find(|t| t.codec_params.codec != CODEC_TYPE_NULL)
        .ok_or_else(|| "Kein unterstützter Audio-Track in der Datei gefunden.".to_string())?;

    let track_id = track.id;
    let codec_params = track.codec_params.clone();
    let mut decoder = symphonia::default::get_codecs()
        .make(&codec_params, &DecoderOptions::default())
        .map_err(|e| format!("Codec wird von audio_core nicht unterstützt: {e}"))?;

    let spec = WavSpec {
        channels: 1,
        sample_rate: TARGET_SR as u32,
        bits_per_sample: 16,
        sample_format: SampleFormat::Int,
    };
    let mut writer = WavWriter::create(out_wav_path, spec)
        .map_err(|e| format!("Ausgabe-WAV konnte nicht angelegt werden: {e}"))?;

    let mut resampler: Option<MonoResamplerTo16k> = None;
    let mut dsp = SpeechDspChain::new(TARGET_SR as u32);
    let mut rnnoise = if mode == FilterMode::Strong {
        Some(RnNoiseStream16k::new()?)
    } else {
        None
    };
    let mut tracker = SilenceTracker::new(TARGET_SR, silence_db, min_silence_sec, trim_long_silence);
    let mut sample_buf: Option<SampleBuffer<f32>> = None;
    let mut mono_buf = Vec::with_capacity(4096);
    let mut buf_16k = Vec::with_capacity(4096);
    let mut buf_rn = Vec::with_capacity(4096);

    loop {
        let packet = match format.next_packet() {
            Ok(p) => p,
            Err(SymphoniaError::IoError(ref io_err))
                if io_err.kind() == std::io::ErrorKind::UnexpectedEof =>
            {
                break;
            }
            Err(SymphoniaError::ResetRequired) => {
                decoder.reset();
                continue;
            }
            Err(e) => return Err(format!("Fehler beim Lesen eines Audio-Pakets: {e}")),
        };

        if packet.track_id() != track_id {
            continue;
        }

        let decoded = match decoder.decode(&packet) {
            Ok(d) => d,
            Err(SymphoniaError::DecodeError(_)) => continue,
            Err(SymphoniaError::IoError(ref io_err))
                if io_err.kind() == std::io::ErrorKind::UnexpectedEof =>
            {
                break;
            }
            Err(e) => return Err(format!("Dekodierungsfehler: {e}")),
        };

        let dspec = *decoded.spec();
        let channels = dspec.channels.count().max(1);
        let src_sr = dspec.rate;
        if resampler.is_none() {
            resampler = Some(MonoResamplerTo16k::new(src_sr)?);
        }

        let capacity = decoded.capacity() as u64;
        let sbuf = sample_buf.get_or_insert_with(|| SampleBuffer::<f32>::new(capacity, dspec));
        if sbuf.capacity() < decoded.frames() * channels {
            *sbuf = SampleBuffer::<f32>::new(capacity, dspec);
        }
        sbuf.copy_interleaved_ref(decoded);

        mono_buf.clear();
        let interleaved = sbuf.samples();
        if channels == 1 {
            mono_buf.extend_from_slice(interleaved);
        } else {
            let inv = 1.0 / (channels as f32);
            for frame in interleaved.chunks_exact(channels) {
                let sum: f32 = frame.iter().copied().sum();
                mono_buf.push(sum * inv);
            }
        }

        buf_16k.clear();
        if let Some(rs) = resampler.as_mut() {
            rs.push(&mono_buf, &mut buf_16k)?;
        }

        if !buf_16k.is_empty() {
            if mode != FilterMode::Off {
                dsp.process_in_place(&mut buf_16k);
            }
            if let Some(rn) = rnnoise.as_mut() {
                buf_rn.clear();
                rn.push(&buf_16k, &mut buf_rn)?;
                if !buf_rn.is_empty() {
                    tracker.push(&buf_rn, |s| {
                        writer
                            .write_sample(f32_to_i16(s))
                            .map_err(|e| format!("WAV-Schreibfehler: {e}"))
                    })?;
                }
            } else {
                tracker.push(&buf_16k, |s| {
                    writer
                        .write_sample(f32_to_i16(s))
                        .map_err(|e| format!("WAV-Schreibfehler: {e}"))
                })?;
            }
        }
    }

    // Restpuffer aus Resampler und RNNoise sauber flushen
    buf_16k.clear();
    if let Some(rs) = resampler.as_mut() {
        rs.flush(&mut buf_16k)?;
    }
    if !buf_16k.is_empty() && mode != FilterMode::Off {
        dsp.process_in_place(&mut buf_16k);
    }

    if let Some(rn) = rnnoise.as_mut() {
        buf_rn.clear();
        if !buf_16k.is_empty() {
            rn.push(&buf_16k, &mut buf_rn)?;
        }
        rn.flush(&mut buf_rn)?;
        if !buf_rn.is_empty() {
            tracker.push(&buf_rn, |s| {
                writer
                    .write_sample(f32_to_i16(s))
                    .map_err(|e| format!("WAV-Schreibfehler: {e}"))
            })?;
        }
    } else if !buf_16k.is_empty() {
        tracker.push(&buf_16k, |s| {
            writer
                .write_sample(f32_to_i16(s))
                .map_err(|e| format!("WAV-Schreibfehler: {e}"))
        })?;
    }

    let result = tracker.finish(|s| {
        writer
            .write_sample(f32_to_i16(s))
            .map_err(|e| format!("WAV-Schreibfehler: {e}"))
    })?;

    writer
        .finalize()
        .map_err(|e| format!("WAV-Abschlussfehler: {e}"))?;

    Ok(result)
}

/// Ermittelt Dauer und Sprechpausen einer bestehenden PCM-WAV im Streaming-Durchlauf.
pub fn detect_wav_silences_impl(
    wav_path: &Path,
    silence_db: f32,
    min_silence_sec: f64,
) -> Result<(f64, Vec<f64>), String> {
    let mut reader = WavReader::open(wav_path)
        .map_err(|e| format!("WAV-Datei konnte nicht geöffnet werden: {e}"))?;
    let spec = reader.spec();
    let sr = spec.sample_rate.max(1) as usize;
    let channels = spec.channels.max(1) as usize;

    let mut tracker = SilenceTracker::new(sr, silence_db, min_silence_sec, false);
    let mut mono_chunk = Vec::with_capacity(SILENCE_WIN_SAMPLES_16K * 4);

    match (spec.sample_format, spec.bits_per_sample) {
        (SampleFormat::Int, 16) => {
            let mut iter = reader.samples::<i16>();
            loop {
                mono_chunk.clear();
                for _ in 0..1024 {
                    let mut sum = 0.0f32;
                    let mut count = 0usize;
                    for _ in 0..channels {
                        match iter.next() {
                            Some(Ok(s)) => {
                                sum += i16_to_f32(s);
                                count += 1;
                            }
                            Some(Err(e)) => return Err(format!("WAV-Lesefehler: {e}")),
                            None => break,
                        }
                    }
                    if count == 0 {
                        break;
                    }
                    mono_chunk.push(sum / (count as f32));
                }
                if mono_chunk.is_empty() {
                    break;
                }
                tracker.push(&mono_chunk, |_| Ok(()))?;
            }
        }
        (SampleFormat::Int, bits) => {
            let max_val = ((1i64 << (bits.saturating_sub(1).min(31))) as f32).max(1.0);
            let mut iter = reader.samples::<i32>();
            loop {
                mono_chunk.clear();
                for _ in 0..1024 {
                    let mut sum = 0.0f32;
                    let mut count = 0usize;
                    for _ in 0..channels {
                        match iter.next() {
                            Some(Ok(s)) => {
                                sum += (s as f32) / max_val;
                                count += 1;
                            }
                            Some(Err(e)) => return Err(format!("WAV-Lesefehler: {e}")),
                            None => break,
                        }
                    }
                    if count == 0 {
                        break;
                    }
                    mono_chunk.push(sum / (count as f32));
                }
                if mono_chunk.is_empty() {
                    break;
                }
                tracker.push(&mono_chunk, |_| Ok(()))?;
            }
        }
        (SampleFormat::Float, _) => {
            let mut iter = reader.samples::<f32>();
            loop {
                mono_chunk.clear();
                for _ in 0..1024 {
                    let mut sum = 0.0f32;
                    let mut count = 0usize;
                    for _ in 0..channels {
                        match iter.next() {
                            Some(Ok(s)) => {
                                sum += s;
                                count += 1;
                            }
                            Some(Err(e)) => return Err(format!("WAV-Lesefehler: {e}")),
                            None => break,
                        }
                    }
                    if count == 0 {
                        break;
                    }
                    mono_chunk.push(sum / (count as f32));
                }
                if mono_chunk.is_empty() {
                    break;
                }
                tracker.push(&mono_chunk, |_| Ok(()))?;
            }
        }
    }

    tracker.finish(|_| Ok(()))
}

// --- PyO3-Bindings ---

#[pyfunction]
#[pyo3(signature = (pcm_bytes, mode = "soft", sample_rate = 16000))]
pub fn clean_pcm16<'py>(
    py: Python<'py>,
    pcm_bytes: &[u8],
    mode: &str,
    sample_rate: u32,
) -> PyResult<Bound<'py, PyBytes>> {
    let parsed_mode = FilterMode::parse(mode).map_err(PyValueError::new_err)?;
    let input = pcm_bytes.to_vec();
    let out = py
        .detach(move || clean_pcm16_impl(&input, parsed_mode, sample_rate))
        .map_err(PyRuntimeError::new_err)?;
    Ok(PyBytes::new(py, &out))
}

#[pyfunction]
#[pyo3(signature = (in_path, out_wav_path, mode = "soft", silence_db = -35.0, min_silence_sec = 0.45, trim_long_silence = false))]
pub fn prepare_wav_and_silences(
    py: Python<'_>,
    in_path: &str,
    out_wav_path: &str,
    mode: &str,
    silence_db: f32,
    min_silence_sec: f64,
    trim_long_silence: bool,
) -> PyResult<(f64, Vec<f64>)> {
    let parsed_mode = FilterMode::parse(mode).map_err(PyValueError::new_err)?;
    let in_p = in_path.to_string();
    let out_p = out_wav_path.to_string();
    py.detach(move || {
        prepare_wav_and_silences_impl(
            Path::new(&in_p),
            Path::new(&out_p),
            parsed_mode,
            silence_db,
            min_silence_sec,
            trim_long_silence,
        )
    })
    .map_err(PyRuntimeError::new_err)
}

#[pyfunction]
#[pyo3(signature = (wav_path, silence_db = -35.0, min_silence_sec = 0.45))]
pub fn detect_wav_silences(
    py: Python<'_>,
    wav_path: &str,
    silence_db: f32,
    min_silence_sec: f64,
) -> PyResult<(f64, Vec<f64>)> {
    let p = wav_path.to_string();
    py.detach(move || detect_wav_silences_impl(Path::new(&p), silence_db, min_silence_sec))
        .map_err(PyRuntimeError::new_err)
}

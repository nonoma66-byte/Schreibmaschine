//! Feature `synth`: Organische Tipp-Variationen und prozedurale, nahtlose Ambience-Loops
//! (völlig frei von zusätzlichen Audio-Crates — nutzt nur `dsp` + `hound`).

use std::f32::consts::PI;
use std::fs::{self, File};
use std::io::{BufWriter, Write};
use std::path::{Path, PathBuf};

use hound::{SampleFormat, WavReader, WavSpec, WavWriter};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

use crate::dsp::{f32_to_i16, i16_to_f32, soft_limit, Biquad, Rng64};

/// Paul-Kellet-Rosa-Rauschfilter (leichtgewichtig & warm).
#[derive(Default)]
struct PinkNoise {
    b0: f32,
    b1: f32,
    b2: f32,
    b3: f32,
    b4: f32,
    b5: f32,
    b6: f32,
}

impl PinkNoise {
    #[inline]
    fn next(&mut self, white: f32) -> f32 {
        self.b0 = 0.99886 * self.b0 + white * 0.0555179;
        self.b1 = 0.99332 * self.b1 + white * 0.0750759;
        self.b2 = 0.96900 * self.b2 + white * 0.1538520;
        self.b3 = 0.86650 * self.b3 + white * 0.3104856;
        self.b4 = 0.55000 * self.b4 + white * 0.5329522;
        self.b5 = -0.7616 * self.b5 - white * 0.0168980;
        let out = self.b0 + self.b1 + self.b2 + self.b3 + self.b4 + self.b5 + self.b6 + white * 0.5362;
        self.b6 = white * 0.115926;
        out * 0.11
    }
}

/// Sanftes Braunrauschen (Leaky Integrator).
#[derive(Default)]
struct BrownNoise {
    last: f32,
}

impl BrownNoise {
    #[inline]
    fn next(&mut self, white: f32) -> f32 {
        self.last = (self.last * 0.992 + white * 0.045).clamp(-1.0, 1.0);
        self.last
    }
}

/// Liest eine WAV-Datei nach kanalgetrennten `f32`-Puffern ein.
fn read_wav_channels(path: &Path) -> Result<(u32, Vec<Vec<f32>>), String> {
    let mut reader = WavReader::open(path)
        .map_err(|e| format!("Basis-WAV konnte nicht geöffnet werden ({}): {e}", path.display()))?;
    let spec = reader.spec();
    let channels = spec.channels.max(1) as usize;
    let mut ch_bufs: Vec<Vec<f32>> = vec![Vec::new(); channels];

    match (spec.sample_format, spec.bits_per_sample) {
        (SampleFormat::Int, 16) => {
            for (idx, s) in reader.samples::<i16>().enumerate() {
                let v = s.map_err(|e| format!("WAV-Lesefehler: {e}"))?;
                ch_bufs[idx % channels].push(i16_to_f32(v));
            }
        }
        (SampleFormat::Int, bits) => {
            let max_val = ((1i64 << (bits.saturating_sub(1).min(31))) as f32).max(1.0);
            for (idx, s) in reader.samples::<i32>().enumerate() {
                let v = s.map_err(|e| format!("WAV-Lesefehler: {e}"))?;
                ch_bufs[idx % channels].push((v as f32) / max_val);
            }
        }
        (SampleFormat::Float, _) => {
            for (idx, s) in reader.samples::<f32>().enumerate() {
                let v = s.map_err(|e| format!("WAV-Lesefehler: {e}"))?;
                ch_bufs[idx % channels].push(v);
            }
        }
    }

    Ok((spec.sample_rate.max(8000), ch_bufs))
}

/// Resampelt einen kurzen Sample-Puffer per kubischer Catmull-Rom-Interpolation (Pitch-Shift).
fn resample_pitch(src: &[f32], rate_ratio: f32) -> Vec<f32> {
    if src.is_empty() {
        return Vec::new();
    }
    let ratio = rate_ratio.clamp(0.5, 2.0) as f64;
    let out_len = (((src.len() as f64) / ratio).round() as usize).max(1);
    let mut out = Vec::with_capacity(out_len);
    let max_idx = (src.len() - 1) as isize;

    let sample_at = |i: isize| -> f32 {
        let clamped = i.clamp(0, max_idx) as usize;
        src[clamped]
    };

    for i in 0..out_len {
        let pos = (i as f64) * ratio;
        let idx = pos.floor() as isize;
        let t = (pos - (idx as f64)) as f32;

        let p0 = sample_at(idx - 1);
        let p1 = sample_at(idx);
        let p2 = sample_at(idx + 1);
        let p3 = sample_at(idx + 2);

        let t2 = t * t;
        let t3 = t2 * t;
        let val = 0.5
            * ((2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3);
        out.push(val);
    }
    out
}

/// Erzeugt `count` subtile Tipp-Variationen aus einer Basis-WAV im Zielordner.
pub fn generate_key_variations_impl(
    in_wav_path: &Path,
    out_dir: &Path,
    count: usize,
    pitch_jitter: f32,
    seed: u64,
) -> Result<Vec<String>, String> {
    if count == 0 || count > 64 {
        return Err(format!("Ungültige Variationsanzahl: {count} (erlaubt: 1..64)."));
    }
    let jitter = pitch_jitter.clamp(0.0, 0.25);
    let (sample_rate, channels) = read_wav_channels(in_wav_path)?;
    if channels.is_empty() || channels[0].is_empty() {
        return Err("Basis-WAV enthält keine Audio-Samples.".to_string());
    }

    fs::create_dir_all(out_dir)
        .map_err(|e| format!("Zielordner konnte nicht angelegt werden: {e}"))?;

    let stem = in_wav_path
        .file_stem()
        .and_then(|s| s.to_str())
        .filter(|s| !s.is_empty())
        .unwrap_or("key");

    let mut rng = Rng64::new(seed);
    let mut created_paths = Vec::with_capacity(count);
    let sr_f = sample_rate as f32;

    for v in 0..count {
        let pitch_factor = 1.0 + rng.next_bipolar() * jitter;
        // Sanfter Tiefpass zwischen 35 % und 46 % der Samplerate (subtile Klangfarben-Nuance)
        let lp_hz = (sr_f * (0.32 + rng.next_f32() * 0.14)).clamp(3200.0, sr_f * 0.46);
        // Leichte Pegel-Nuance (-8 % bis +5 %)
        let gain = 0.92 + rng.next_f32() * 0.13;

        let mut processed_ch: Vec<Vec<f32>> = Vec::with_capacity(channels.len());
        for ch in &channels {
            let mut resampled = resample_pitch(ch, pitch_factor);
            let mut lp = Biquad::lowpass(sr_f, lp_hz, 0.7071);
            for s in &mut resampled {
                *s = soft_limit(lp.process(*s) * gain);
            }
            // Winzige 2-ms-Ausblendung am Ende gegen eventuelles Restknacken
            let fade = ((sr_f * 0.002) as usize).min(resampled.len());
            let len = resampled.len();
            for i in 0..fade {
                let k = 1.0 - (i as f32 / fade as f32);
                resampled[len - fade + i] *= k;
            }
            processed_ch.push(resampled);
        }

        let out_path: PathBuf = out_dir.join(format!("{stem}_v{v}.wav"));
        let spec = WavSpec {
            channels: processed_ch.len() as u16,
            sample_rate,
            bits_per_sample: 16,
            sample_format: SampleFormat::Int,
        };
        let mut writer = WavWriter::create(&out_path, spec)
            .map_err(|e| format!("Variations-WAV konnte nicht erstellt werden: {e}"))?;

        let frame_count = processed_ch[0].len();
        for f in 0..frame_count {
            for ch in &processed_ch {
                writer
                    .write_sample(f32_to_i16(ch[f]))
                    .map_err(|e| format!("WAV-Schreibfehler: {e}"))?;
            }
        }
        writer
            .finalize()
            .map_err(|e| format!("WAV-Abschlussfehler: {e}"))?;

        created_paths.push(out_path.to_string_lossy().to_string());
    }

    Ok(created_paths)
}

/// Schneller Quadratur-Oszillator (erzeugt Sinus ohne `sin()`-Aufruf pro Sample).
struct FastOsc {
    c: f32,
    s: f32,
    dc: f32,
    ds: f32,
    step: u32,
}

impl FastOsc {
    fn new(freq_hz: f32, sample_rate: f32, phase_rad: f32) -> Self {
        let w = 2.0 * PI * freq_hz / sample_rate;
        Self {
            c: phase_rad.cos(),
            s: phase_rad.sin(),
            dc: w.cos(),
            ds: w.sin(),
            step: 0,
        }
    }

    #[inline]
    fn next_sin(&mut self) -> f32 {
        let out = self.s;
        let nc = self.c * self.dc - self.s * self.ds;
        let ns = self.s * self.dc + self.c * self.ds;
        self.c = nc;
        self.s = ns;
        self.step = self.step.wrapping_add(1);
        if (self.step & 4095) == 0 {
            let inv = 1.0 / (self.c * self.c + self.s * self.s).sqrt().max(1e-6);
            self.c *= inv;
            self.s *= inv;
        }
        out
    }
}

/// Schreibt Stereo-`f32`-Puffer extrem schnell als 16-Bit-PCM-WAV (ein einziger gebufferter Schreibvorgang).
fn write_stereo_wav_fast(path: &Path, sample_rate: u32, left: &[f32], right: &[f32]) -> Result<(), String> {
    let n = left.len().min(right.len());
    let data_bytes = (n * 4) as u32;
    let riff_size = 36u32.saturating_add(data_bytes);
    let byte_rate = sample_rate * 4;

    let file = File::create(path)
        .map_err(|e| format!("Ambience-WAV konnte nicht angelegt werden: {e}"))?;
    let mut w = BufWriter::with_capacity(256 * 1024, file);

    // 44-Byte Standard-RIFF-PCM-Header
    let mut hdr = [0u8; 44];
    hdr[0..4].copy_from_slice(b"RIFF");
    hdr[4..8].copy_from_slice(&riff_size.to_le_bytes());
    hdr[8..12].copy_from_slice(b"WAVE");
    hdr[12..16].copy_from_slice(b"fmt ");
    hdr[16..20].copy_from_slice(&16u32.to_le_bytes());
    hdr[20..22].copy_from_slice(&1u16.to_le_bytes()); // PCM
    hdr[22..24].copy_from_slice(&2u16.to_le_bytes()); // Stereo
    hdr[24..28].copy_from_slice(&sample_rate.to_le_bytes());
    hdr[28..32].copy_from_slice(&byte_rate.to_le_bytes());
    hdr[32..34].copy_from_slice(&4u16.to_le_bytes()); // Block align
    hdr[34..36].copy_from_slice(&16u16.to_le_bytes()); // Bits per sample
    hdr[36..40].copy_from_slice(b"data");
    hdr[40..44].copy_from_slice(&data_bytes.to_le_bytes());
    w.write_all(&hdr)
        .map_err(|e| format!("WAV-Header-Schreibfehler: {e}"))?;

    let mut chunk = [0u8; 4096];
    let mut pos = 0usize;
    for i in 0..n {
        let l = f32_to_i16(left[i]).to_le_bytes();
        let r = f32_to_i16(right[i]).to_le_bytes();
        chunk[pos] = l[0];
        chunk[pos + 1] = l[1];
        chunk[pos + 2] = r[0];
        chunk[pos + 3] = r[1];
        pos += 4;
        if pos == chunk.len() {
            w.write_all(&chunk)
                .map_err(|e| format!("WAV-Schreibfehler: {e}"))?;
            pos = 0;
        }
    }
    if pos > 0 {
        w.write_all(&chunk[..pos])
            .map_err(|e| format!("WAV-Schreibfehler: {e}"))?;
    }
    w.flush().map_err(|e| format!("WAV-Flush-Fehler: {e}"))?;
    Ok(())
}

/// Überblendet einen Stereo-Puffer der Länge `n + cf` per Equal-Power-Crossfade nahtlos auf `n`.
fn crossfade_stereo_loop(left: &mut Vec<f32>, right: &mut Vec<f32>, n: usize, cf: usize) {
    let cf = cf.min(n).min(left.len().saturating_sub(n));
    for i in 0..cf {
        let t = (i as f32) / (cf as f32);
        // Equal-Power-Kurve: sin^2 + cos^2 = 1 -> konstanter Lautheitseindruck am Loop-Übergang
        let fade_in = (t * PI * 0.5).sin();
        let fade_out = (t * PI * 0.5).cos();
        left[i] = soft_limit(left[i] * fade_in + left[n + i] * fade_out);
        right[i] = soft_limit(right[i] * fade_in + right[n + i] * fade_out);
    }
    left.truncate(n);
    right.truncate(n);
}

/// Erzeugt eine nahtlose Stereo-Ambience-Loop-WAV für das gewünschte Preset.
pub fn generate_ambience_impl(
    preset: &str,
    out_wav_path: &Path,
    duration_sec: f64,
    sample_rate: u32,
    seed: u64,
) -> Result<(), String> {
    if !(2.0..=120.0).contains(&duration_sec) {
        return Err(format!(
            "Ungültige Ambience-Dauer: {duration_sec:.2} s (erlaubt: 2.0..120.0 s)."
        ));
    }
    if !(8000..=96000).contains(&sample_rate) {
        return Err(format!(
            "Ungültige Samplerate: {sample_rate} Hz (erlaubt: 8000..96000 Hz)."
        ));
    }

    let preset_key = preset.trim().to_ascii_lowercase();
    if !matches!(
        preset_key.as_str(),
        "rain" | "fireplace" | "scifi_hum" | "clock_room" | "clockwork_steam" | "soft_room"
    ) {
        return Err(format!(
            "Unbekanntes Ambience-Preset '{preset}' (erlaubt: rain, fireplace, scifi_hum, clock_room, clockwork_steam, soft_room)."
        ));
    }

    let sr = sample_rate as f32;
    let n = (duration_sec * (sample_rate as f64)).round() as usize;
    let cf_sec = 2.0_f64.min(duration_sec * 0.25);
    let cf = (cf_sec * (sample_rate as f64)).round() as usize;
    let total = n + cf;

    let mut left = vec![0.0f32; total];
    let mut right = vec![0.0f32; total];
    let mut rng = Rng64::new(seed);

    match preset_key.as_str() {
        "rain" => {
            let mut pink_l = PinkNoise::default();
            let mut pink_r = PinkNoise::default();
            let mut brown_l = BrownNoise::default();
            let mut brown_r = BrownNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 2600.0, 0.6);
            let mut lp_r = Biquad::lowpass(sr, 2400.0, 0.6);
            let mut hp_l = Biquad::highpass(sr, 140.0, 0.7);
            let mut hp_r = Biquad::highpass(sr, 140.0, 0.7);

            let mut swell_osc = FastOsc::new(0.14, sr, 0.0);
            for i in 0..total {
                let swell = 0.88 + 0.12 * swell_osc.next_sin();
                let wl = rng.next_bipolar();
                let wr = rng.next_bipolar();
                let base_l = pink_l.next(wl) * 0.30 + brown_l.next(wl) * 0.12;
                let base_r = pink_r.next(wr) * 0.30 + brown_r.next(wr) * 0.12;
                left[i] = hp_l.process(lp_l.process(base_l)) * swell * 0.55;
                right[i] = hp_r.process(lp_r.process(base_r)) * swell * 0.55;
            }

            // Zufällige weiche Tropfen-Impulse im Stereo-Panorama
            let drop_count = ((duration_sec + cf_sec) * 24.0) as usize;
            for _ in 0..drop_count {
                let start = (rng.next_f32() * ((total.saturating_sub(800)) as f32)) as usize;
                let freq = 750.0 + rng.next_f32() * 1900.0;
                let amp = 0.02 + rng.next_f32() * 0.06;
                let pan = rng.next_f32(); // 0 = links, 1 = rechts
                let decay = 120.0 + rng.next_f32() * 160.0;
                let len = ((sr * 0.035) as usize).min(total - start);
                for k in 0..len {
                    let kt = (k as f32) / sr;
                    let env = (-kt * decay).exp() * (1.0 - (-kt * 1800.0).exp());
                    let s = (2.0 * PI * freq * kt).sin() * env * amp;
                    left[start + k] += s * (1.0 - pan * 0.7);
                    right[start + k] += s * (0.3 + pan * 0.7);
                }
            }
        }

        "fireplace" => {
            let mut brown_l = BrownNoise::default();
            let mut brown_r = BrownNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 250.0, 0.7);
            let mut lp_r = Biquad::lowpass(sr, 235.0, 0.7);

            // Ganz ruhige, langsame Kamin-Glut-Bewegung (8–11 s pro Welle, nur ±10 % statt nervösem Pumpen)
            let mut mod_l1 = FastOsc::new(0.09, sr, 0.0);
            let mut mod_r1 = FastOsc::new(0.13, sr, 1.3);
            for i in 0..total {
                let mod_l = 0.88 + 0.10 * mod_l1.next_sin();
                let mod_r = 0.88 + 0.10 * mod_r1.next_sin();
                let bl = brown_l.next(rng.next_bipolar());
                let br = brown_r.next(rng.next_bipolar());
                left[i] = lp_l.process(bl) * mod_l * 0.42;
                right[i] = lp_r.process(br) * mod_r * 0.42;
            }

            // Unregelmäßige Knister- & Knack-Impulse
            let crackle_count = ((duration_sec + cf_sec) * 14.0) as usize;
            for _ in 0..crackle_count {
                let start = (rng.next_f32() * ((total.saturating_sub(400)) as f32)) as usize;
                let amp = 0.04 + rng.next_f32() * 0.14;
                let pan = rng.next_f32();
                let len = ((sr * (0.004 + rng.next_f32() * 0.014)) as usize).min(total - start);
                let mut bp = Biquad::bandpass(sr, 1800.0 + rng.next_f32() * 3400.0, 2.2);
                for k in 0..len {
                    let kt = (k as f32) / sr;
                    let env = (-kt * 420.0).exp();
                    let s = bp.process(rng.next_bipolar()) * env * amp;
                    left[start + k] += s * (1.0 - pan * 0.75);
                    right[start + k] += s * (0.25 + pan * 0.75);
                }
            }
        }

        "scifi_hum" => {
            let mut pink_l = PinkNoise::default();
            let mut pink_r = PinkNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 520.0, 0.7);
            let mut lp_r = Biquad::lowpass(sr, 480.0, 0.7);
            let mut lfo_l_osc = FastOsc::new(0.16, sr, 0.0);
            let mut lfo_r_osc = FastOsc::new(0.16, sr, 1.4);
            let mut osc1 = FastOsc::new(55.0, sr, 0.0);
            let mut osc2 = FastOsc::new(82.41, sr, 0.3);
            let mut osc3 = FastOsc::new(110.0, sr, 0.7);
            let tri_inc = 55.0 / sr;
            let mut tri_phase = 0.0f32;
            for i in 0..total {
                let lfo_l = 0.80 + 0.20 * lfo_l_osc.next_sin();
                let lfo_r = 0.80 + 0.20 * lfo_r_osc.next_sin();

                let f1 = osc1.next_sin();
                let f2 = osc2.next_sin() * 0.45;
                let f3 = osc3.next_sin() * 0.25;
                let tri = (4.0 * (tri_phase - 0.5).abs() - 1.0) * 0.18;
                tri_phase += tri_inc;
                if tri_phase >= 1.0 {
                    tri_phase -= 1.0;
                }

                let air_l = lp_l.process(pink_l.next(rng.next_bipolar())) * 0.08;
                let air_r = lp_r.process(pink_r.next(rng.next_bipolar())) * 0.08;

                left[i] = ((f1 + f2 + f3 + tri) * 0.095 * lfo_l) + air_l;
                right[i] = ((f1 + f2 * 0.95 + f3 * 1.05 + tri) * 0.095 * lfo_r) + air_r;
            }
        }

        "clock_room" => {
            let mut brown_l = BrownNoise::default();
            let mut brown_r = BrownNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 340.0, 0.7);
            let mut lp_r = Biquad::lowpass(sr, 320.0, 0.7);

            for i in 0..total {
                left[i] = lp_l.process(brown_l.next(rng.next_bipolar())) * 0.05;
                right[i] = lp_r.process(brown_r.next(rng.next_bipolar())) * 0.05;
            }

            // Gemächliche, tiefe Archiv-Standuhr: 1 Schlag pro Sekunde (Tick bei geraden, Tack bei ungeraden Sekunden -> 2-s-Pendelzyklus)
            let total_secs = (duration_sec + cf_sec).ceil() as usize;
            for step in 0..total_secs {
                let start = ((step as f64) * (sample_rate as f64)).round() as usize;
                if start >= total {
                    break;
                }
                let is_tick = step % 2 == 0;
                // Tiefer, warmer Holz-/Messing-Korpus statt hellem Piepsen
                let f_low = if is_tick { 195.0 } else { 160.0 };
                let f_mid = if is_tick { 540.0 } else { 425.0 };
                let f_hi = if is_tick { 860.0 } else { 675.0 };
                let amp = if is_tick { 0.17 } else { 0.13 };
                let len = ((sr * 0.048) as usize).min(total - start);
                let mut tick_lp = Biquad::lowpass(sr, 1550.0, 0.7);
                for k in 0..len {
                    let kt = (k as f32) / sr;
                    let atk = (kt * 900.0).min(1.0);
                    let env_body = atk * (-kt * 115.0).exp();
                    let env_click = atk * (-kt * 320.0).exp();
                    let body = (2.0 * PI * f_low * kt).sin() * 0.42
                        + (2.0 * PI * f_mid * kt).sin() * 0.43
                        + (2.0 * PI * f_hi * kt).sin() * 0.15;
                    let wood_click = rng.next_bipolar() * env_click * 0.30;
                    let s = tick_lp.process(body * env_body + wood_click) * amp;
                    left[start + k] += s * 0.94;
                    right[start + k] += s * 1.00;
                }
            }
        }

        "clockwork_steam" => {
            let mut pink_l = PinkNoise::default();
            let mut pink_r = PinkNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 650.0, 0.7);
            let mut lp_r = Biquad::lowpass(sr, 620.0, 0.7);

            let mut hum_osc = FastOsc::new(72.0, sr, 0.0);
            for i in 0..total {
                let mech_hum = hum_osc.next_sin() * 0.025;
                left[i] = lp_l.process(pink_l.next(rng.next_bipolar())) * 0.09 + mech_hum;
                right[i] = lp_r.process(pink_r.next(rng.next_bipolar())) * 0.09 + mech_hum;
            }

            // Metallisches Pendel-Ticken (alle 0,5 s)
            let total_half_secs = ((duration_sec + cf_sec) * 2.0).ceil() as usize;
            for step in 0..total_half_secs {
                let start = ((step as f64) * 0.5 * (sample_rate as f64)).round() as usize;
                if start >= total {
                    break;
                }
                let is_tick = step % 2 == 0;
                let f1 = if is_tick { 1480.0 } else { 1260.0 };
                let f2 = if is_tick { 3120.0 } else { 2690.0 };
                let len = ((sr * 0.055) as usize).min(total - start);
                for k in 0..len {
                    let kt = (k as f32) / sr;
                    let env = (-kt * 95.0).exp();
                    let s = ((2.0 * PI * f1 * kt).sin() * 0.65 + (2.0 * PI * f2 * kt).sin() * 0.35)
                        * env
                        * 0.11;
                    left[start + k] += s * 1.0;
                    right[start + k] += s * 0.85;
                }
            }

            // Sporadisches, weiches Dampf-Zischen (Bandpass-gefiltert)
            let hiss_count = ((duration_sec + cf_sec) / 4.5).max(2.0) as usize;
            for h in 0..hiss_count {
                let center_sec = ((h as f64) + 0.35 + 0.3 * (rng.next_f32() as f64)) * 4.5;
                let start = (center_sec * (sample_rate as f64)).round() as usize;
                if start >= total.saturating_sub(1000) {
                    continue;
                }
                let dur = 0.65 + (rng.next_f32() as f64) * 0.65;
                let len = ((dur * (sample_rate as f64)) as usize).min(total - start);
                let pan = rng.next_f32();
                let mut bp = Biquad::bandpass(sr, 2600.0 + rng.next_f32() * 900.0, 1.4);
                for k in 0..len {
                    let frac = (k as f32) / (len as f32);
                    let env = (frac * PI).sin().powi(2);
                    let s = bp.process(rng.next_bipolar()) * env * 0.085;
                    left[start + k] += s * (1.0 - pan * 0.6);
                    right[start + k] += s * (0.4 + pan * 0.6);
                }
            }
        }

        "soft_room" => {
            let mut pink_l = PinkNoise::default();
            let mut pink_r = PinkNoise::default();
            let mut brown_l = BrownNoise::default();
            let mut brown_r = BrownNoise::default();
            let mut lp_l = Biquad::lowpass(sr, 480.0, 0.6);
            let mut lp_r = Biquad::lowpass(sr, 460.0, 0.6);

            let mut breath_osc = FastOsc::new(0.08, sr, 0.0);
            for i in 0..total {
                let breath = 0.92 + 0.08 * breath_osc.next_sin();
                let wl = rng.next_bipolar();
                let wr = rng.next_bipolar();
                let sl = pink_l.next(wl) * 0.08 + brown_l.next(wl) * 0.10;
                let sr_v = pink_r.next(wr) * 0.08 + brown_r.next(wr) * 0.10;
                left[i] = lp_l.process(sl) * breath * 0.45;
                right[i] = lp_r.process(sr_v) * breath * 0.45;
            }
        }

        _ => unreachable!(),
    }

    crossfade_stereo_loop(&mut left, &mut right, n, cf);

    if let Some(parent) = out_wav_path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)
                .map_err(|e| format!("Ausgabe-Ordner konnte nicht erstellt werden: {e}"))?;
        }
    }

    write_stereo_wav_fast(out_wav_path, sample_rate, &left, &right)?;

    Ok(())
}

// --- PyO3-Bindings ---

#[pyfunction]
#[pyo3(signature = (in_wav_path, out_dir, count = 6, pitch_jitter = 0.03, seed = 42))]
pub fn generate_key_variations(
    py: Python<'_>,
    in_wav_path: &str,
    out_dir: &str,
    count: usize,
    pitch_jitter: f32,
    seed: u64,
) -> PyResult<Vec<String>> {
    let in_p = in_wav_path.to_string();
    let out_p = out_dir.to_string();
    py.detach(move || {
        generate_key_variations_impl(Path::new(&in_p), Path::new(&out_p), count, pitch_jitter, seed)
    })
    .map_err(|e| {
        if e.starts_with("Ungültige") {
            PyValueError::new_err(e)
        } else {
            PyRuntimeError::new_err(e)
        }
    })
}

#[pyfunction]
#[pyo3(signature = (preset, out_wav_path, duration_sec = 25.0, sample_rate = 44100, seed = 42))]
pub fn generate_ambience(
    py: Python<'_>,
    preset: &str,
    out_wav_path: &str,
    duration_sec: f64,
    sample_rate: u32,
    seed: u64,
) -> PyResult<()> {
    let preset_s = preset.to_string();
    let out_p = out_wav_path.to_string();
    py.detach(move || {
        generate_ambience_impl(&preset_s, Path::new(&out_p), duration_sec, sample_rate, seed)
    })
    .map_err(|e| {
        if e.starts_with("Ungültige") || e.starts_with("Unbekanntes") {
            PyValueError::new_err(e)
        } else {
            PyRuntimeError::new_err(e)
        }
    })
}

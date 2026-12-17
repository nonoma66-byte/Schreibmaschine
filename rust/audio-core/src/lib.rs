//! `audio-core`: Neutrales Rust/PyO3-Audiomodul für SchreibmaschinePY und Screenmaschine.
//!
//! Cargo-Features:
//! - `speech`: Patentfreie Audio-Dekodierung (`symphonia`), Resampling (`rubato`),
//!   Sprach-DSP (`dsp`), neuronale Rauschunterdrückung (`nnnoiseless`) & Pausenerkennung.
//! - `synth`: Deterministische Tipp-Variationen und nahtlose prozedurale Ambience-Loops.

mod dsp;

#[cfg(feature = "speech")]
mod speech;

#[cfg(feature = "synth")]
mod synth;

use pyo3::prelude::*;

/// Liefert die einkompilierten Feature-Namen (z. B. `["speech", "synth"]` oder `["synth"]`).
#[pyfunction]
fn capabilities() -> Vec<&'static str> {
    #[allow(unused_mut)]
    let mut caps = Vec::new();
    #[cfg(feature = "speech")]
    caps.push("speech");
    #[cfg(feature = "synth")]
    caps.push("synth");
    caps
}

#[pymodule]
fn audio_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(capabilities, m)?)?;

    #[cfg(feature = "speech")]
    {
        m.add_function(wrap_pyfunction!(speech::clean_pcm16, m)?)?;
        m.add_function(wrap_pyfunction!(speech::prepare_wav_and_silences, m)?)?;
        m.add_function(wrap_pyfunction!(speech::detect_wav_silences, m)?)?;
    }

    #[cfg(feature = "synth")]
    {
        m.add_function(wrap_pyfunction!(synth::generate_key_variations, m)?)?;
        m.add_function(wrap_pyfunction!(synth::generate_ambience, m)?)?;
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f32::consts::PI;

    #[test]
    fn test_capabilities_not_empty_with_default_or_feature() {
        let caps = capabilities();
        #[cfg(feature = "speech")]
        assert!(caps.contains(&"speech"));
        #[cfg(feature = "synth")]
        assert!(caps.contains(&"synth"));
    }

    #[test]
    fn test_dsp_agc_does_not_boost_near_silence() {
        let mut chain = dsp::SpeechDspChain::new(16_000);
        // Sehr leises Grundrauschen (-60 dBFS) darf nicht auf Ziel-RMS hochgezogen werden.
        let mut samples = vec![0.001f32; 4000];
        for (i, s) in samples.iter_mut().enumerate() {
            *s = ((i as f32 * 0.37).sin()) * 0.001;
        }
        chain.process_in_place(&mut samples);
        let out_db = dsp::rms_db(&samples[1000..]);
        assert!(
            out_db < -40.0,
            "Leises Rauschen wurde unerwartet hochgezogen: {out_db} dBFS"
        );
    }

    #[cfg(feature = "speech")]
    #[test]
    fn test_clean_pcm16_soft_and_strong() {
        // 0,5 s Sprache-ähnliches 440-Hz-Signal bei 16 kHz
        let n = 8000;
        let mut pcm = Vec::with_capacity(n * 2);
        for i in 0..n {
            let t = i as f32 / 16_000.0;
            let s = ((2.0 * PI * 440.0 * t).sin() * 0.15 * 32767.0) as i16;
            pcm.extend_from_slice(&s.to_le_bytes());
        }
        let soft = speech::clean_pcm16_impl(&pcm, speech::FilterMode::Soft, 16_000).unwrap();
        assert_eq!(soft.len(), pcm.len());

        let strong = speech::clean_pcm16_impl(&pcm, speech::FilterMode::Strong, 16_000).unwrap();
        assert_eq!(strong.len(), pcm.len());
    }

    #[cfg(feature = "speech")]
    #[test]
    fn test_prepare_and_detect_silences_wav() {
        let dir = std::env::temp_dir().join("audio_core_rust_test_speech");
        let _ = std::fs::create_dir_all(&dir);
        let in_wav = dir.join("in_test.wav");
        let out_wav = dir.join("out_16k.wav");

        // 1 s Ton, 1 s Stille, 1 s Ton bei 44.1 kHz Stereo
        let spec = hound::WavSpec {
            channels: 2,
            sample_rate: 44_100,
            bits_per_sample: 16,
            sample_format: hound::SampleFormat::Int,
        };
        let mut w = hound::WavWriter::create(&in_wav, spec).unwrap();
        for i in 0..(44_100 * 3) {
            let sec = i as f32 / 44_100.0;
            let amp = if (1.0..2.0).contains(&sec) { 0.0 } else { 0.3 };
            let s = ((2.0 * PI * 440.0 * sec).sin() * amp * 32767.0) as i16;
            w.write_sample(s).unwrap();
            w.write_sample(s).unwrap();
        }
        w.finalize().unwrap();

        let (dur, sils) = speech::prepare_wav_and_silences_impl(
            &in_wav,
            &out_wav,
            speech::FilterMode::Soft,
            -35.0,
            0.45,
            false,
        )
        .unwrap();
        assert!((dur - 3.0).abs() < 0.15, "Unerwartete Dauer: {dur}");
        assert!(
            !sils.is_empty() && (sils[0] - 1.5).abs() < 0.25,
            "Pause nicht bei ~1.5 s erkannt: {sils:?}"
        );

        let (dur2, sils2) = speech::detect_wav_silences_impl(&out_wav, -35.0, 0.45).unwrap();
        assert!((dur2 - dur).abs() < 0.05);
        assert!(!sils2.is_empty());

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[cfg(feature = "synth")]
    #[test]
    fn test_synth_variations_and_ambience() {
        let dir = std::env::temp_dir().join("audio_core_rust_test_synth");
        let _ = std::fs::create_dir_all(&dir);
        let base_wav = dir.join("base_key.wav");

        let spec = hound::WavSpec {
            channels: 1,
            sample_rate: 22_050,
            bits_per_sample: 16,
            sample_format: hound::SampleFormat::Int,
        };
        let mut w = hound::WavWriter::create(&base_wav, spec).unwrap();
        for i in 0..700 {
            let t = i as f32 / 22_050.0;
            let s = ((2.0 * PI * 1200.0 * t).sin() * (-t * 120.0).exp() * 20000.0) as i16;
            w.write_sample(s).unwrap();
        }
        w.finalize().unwrap();

        let vars = synth::generate_key_variations_impl(&base_wav, &dir, 6, 0.03, 42).unwrap();
        assert_eq!(vars.len(), 6);
        for p in &vars {
            assert!(std::path::Path::new(p).is_file());
        }

        for preset in [
            "rain",
            "fireplace",
            "scifi_hum",
            "clock_room",
            "clockwork_steam",
            "soft_room",
        ] {
            let out_amb = dir.join(format!("amb_{preset}.wav"));
            synth::generate_ambience_impl(preset, &out_amb, 4.0, 44_100, 42).unwrap();
            let reader = hound::WavReader::open(&out_amb).unwrap();
            assert_eq!(reader.spec().channels, 2);
            assert_eq!(reader.spec().sample_rate, 44_100);
            assert_eq!(reader.duration(), 44_100 * 4);
        }

        let _ = std::fs::remove_dir_all(&dir);
    }
}

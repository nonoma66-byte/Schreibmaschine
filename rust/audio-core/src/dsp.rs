//! Abhängigkeitsfreie DSP-Bausteine für `audio-core` (gemeinsam genutzt von `speech` und `synth`).
#![allow(dead_code)]

use std::f32::consts::PI;

/// Schneller, deterministischer PRNG (Xorshift64*) ohne externe Crate-Abhängigkeit.
#[derive(Clone, Debug)]
pub struct Rng64 {
    state: u64,
}

impl Rng64 {
    pub fn new(seed: u64) -> Self {
        // 0 ist Fixpunkt von Xorshift64 -> deterministisch auf einen Startwert mischen.
        let s = if seed == 0 {
            0x9E37_79B9_7F4A_7C15
        } else {
            seed ^ 0xA076_1D64_78BD_642F
        };
        Self { state: s }
    }

    #[inline]
    pub fn next_u64(&mut self) -> u64 {
        let mut x = self.state;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.state = x;
        x.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }

    /// Gleichverteilt in `[0.0, 1.0)`.
    #[inline]
    pub fn next_f32(&mut self) -> f32 {
        ((self.next_u64() >> 40) as f32) * (1.0 / 16_777_216.0)
    }

    /// Gleichverteilt in `[-1.0, 1.0]`.
    #[inline]
    pub fn next_bipolar(&mut self) -> f32 {
        self.next_f32() * 2.0 - 1.0
    }
}

/// Konvertiert ein `i16`-Sample nach `f32` in `[-1.0, 1.0]`.
#[inline]
pub fn i16_to_f32(s: i16) -> f32 {
    (s as f32) / 32768.0
}

/// Konvertiert ein `f32`-Sample sauber begrenzt nach `i16`.
#[inline]
pub fn f32_to_i16(s: f32) -> i16 {
    let clamped = s.clamp(-1.0, 1.0);
    (clamped * 32767.0).round() as i16
}

/// Berechnet den RMS-Pegel eines Sample-Blocks in dBFS (Untergrenze -120 dB).
pub fn rms_db(samples: &[f32]) -> f32 {
    if samples.is_empty() {
        return -120.0;
    }
    let sum_sq: f64 = samples.iter().map(|&s| (s as f64) * (s as f64)).sum();
    let rms = (sum_sq / (samples.len() as f64)).sqrt();
    if rms <= 1e-6 {
        -120.0
    } else {
        (20.0 * rms.log10()) as f32
    }
}

/// Sanfter Soft-Limiter auf `tanh`-Basis (linear unterhalb 0.80, weiches Knie bis 0.98).
#[inline]
pub fn soft_limit(x: f32) -> f32 {
    let ax = x.abs();
    if ax <= 0.80 {
        x
    } else {
        let excess = (ax - 0.80) / 0.20;
        x.signum() * (0.80 + 0.19 * excess.tanh())
    }
}

/// Einfacher DC-Offset-Blocker (`y[n] = x[n] - x[n-1] + r * y[n-1]`).
#[derive(Clone, Debug)]
pub struct DcBlocker {
    r: f32,
    prev_in: f32,
    prev_out: f32,
}

impl DcBlocker {
    pub fn new(sample_rate: f32) -> Self {
        // Grenzfrequenz ca. 10 Hz
        let r = (1.0 - (2.0 * PI * 10.0 / sample_rate.max(1000.0))).clamp(0.95, 0.999);
        Self {
            r,
            prev_in: 0.0,
            prev_out: 0.0,
        }
    }

    #[inline]
    pub fn process(&mut self, x: f32) -> f32 {
        let y = x - self.prev_in + self.r * self.prev_out;
        self.prev_in = x;
        self.prev_out = y;
        y
    }
}

/// Klassischer Biquad-Filter (Direct Form II Transposed, RBJ Audio EQ Cookbook).
#[derive(Clone, Debug)]
pub struct Biquad {
    b0: f32,
    b1: f32,
    b2: f32,
    a1: f32,
    a2: f32,
    z1: f32,
    z2: f32,
}

impl Biquad {
    pub fn highpass(sample_rate: f32, freq_hz: f32, q: f32) -> Self {
        let f = freq_hz.clamp(10.0, sample_rate * 0.45);
        let w0 = 2.0 * PI * f / sample_rate;
        let cos_w0 = w0.cos();
        let alpha = w0.sin() / (2.0 * q.max(0.1));

        let b0 = (1.0 + cos_w0) * 0.5;
        let b1 = -(1.0 + cos_w0);
        let b2 = (1.0 + cos_w0) * 0.5;
        let a0 = 1.0 + alpha;
        let a1 = -2.0 * cos_w0;
        let a2 = 1.0 - alpha;

        Self {
            b0: b0 / a0,
            b1: b1 / a0,
            b2: b2 / a0,
            a1: a1 / a0,
            a2: a2 / a0,
            z1: 0.0,
            z2: 0.0,
        }
    }

    pub fn lowpass(sample_rate: f32, freq_hz: f32, q: f32) -> Self {
        let f = freq_hz.clamp(20.0, sample_rate * 0.48);
        let w0 = 2.0 * PI * f / sample_rate;
        let cos_w0 = w0.cos();
        let alpha = w0.sin() / (2.0 * q.max(0.1));

        let b0 = (1.0 - cos_w0) * 0.5;
        let b1 = 1.0 - cos_w0;
        let b2 = (1.0 - cos_w0) * 0.5;
        let a0 = 1.0 + alpha;
        let a1 = -2.0 * cos_w0;
        let a2 = 1.0 - alpha;

        Self {
            b0: b0 / a0,
            b1: b1 / a0,
            b2: b2 / a0,
            a1: a1 / a0,
            a2: a2 / a0,
            z1: 0.0,
            z2: 0.0,
        }
    }

    pub fn bandpass(sample_rate: f32, freq_hz: f32, q: f32) -> Self {
        let f = freq_hz.clamp(20.0, sample_rate * 0.45);
        let w0 = 2.0 * PI * f / sample_rate;
        let cos_w0 = w0.cos();
        let alpha = w0.sin() / (2.0 * q.max(0.1));

        let b0 = alpha;
        let b1 = 0.0;
        let b2 = -alpha;
        let a0 = 1.0 + alpha;
        let a1 = -2.0 * cos_w0;
        let a2 = 1.0 - alpha;

        Self {
            b0: b0 / a0,
            b1: b1 / a0,
            b2: b2 / a0,
            a1: a1 / a0,
            a2: a2 / a0,
            z1: 0.0,
            z2: 0.0,
        }
    }

    #[inline]
    pub fn process(&mut self, x: f32) -> f32 {
        let y = self.b0 * x + self.z1;
        self.z1 = self.b1 * x - self.a1 * y + self.z2;
        self.z2 = self.b2 * x - self.a2 * y;
        y
    }
}

/// Weiches Noise Gate mit Attack- (~5 ms) und Release-Rampe (~80 ms) gegen Klick-Artefakte.
#[derive(Clone, Debug)]
pub struct SoftNoiseGate {
    threshold_lin: f32,
    floor_gain: f32,
    env_coeff: f32,
    attack_coeff: f32,
    release_coeff: f32,
    envelope: f32,
    gain: f32,
}

impl SoftNoiseGate {
    pub fn new(sample_rate: f32, threshold_db: f32, attack_ms: f32, release_ms: f32) -> Self {
        let sr = sample_rate.max(1000.0);
        let threshold_lin = 10.0_f32.powf(threshold_db / 20.0);
        // Sanfte Absenkung (-10 dB) statt starkem Abschneiden, damit auch leise Sprache klar bleibt.
        let floor_gain = 10.0_f32.powf(-10.0 / 20.0);
        let env_coeff = (-1.0 / (0.010 * sr)).exp();
        let attack_coeff = (-1.0 / ((attack_ms.max(0.5) * 0.001) * sr)).exp();
        let release_coeff = (-1.0 / ((release_ms.max(5.0) * 0.001) * sr)).exp();
        Self {
            threshold_lin,
            floor_gain,
            env_coeff,
            attack_coeff,
            release_coeff,
            envelope: 0.0,
            gain: floor_gain,
        }
    }

    #[inline]
    pub fn process(&mut self, x: f32) -> f32 {
        let ax = x.abs();
        self.envelope = self.env_coeff * self.envelope + (1.0 - self.env_coeff) * ax;

        let target_gain = if self.envelope >= self.threshold_lin {
            1.0
        } else if self.envelope <= self.threshold_lin * 0.25 {
            self.floor_gain
        } else {
            // Weicher Übergang im Kniebereich
            let ratio = (self.envelope - self.threshold_lin * 0.25) / (self.threshold_lin * 0.75);
            self.floor_gain + ratio * (1.0 - self.floor_gain)
        };

        let coeff = if target_gain > self.gain {
            self.attack_coeff
        } else {
            self.release_coeff
        };
        self.gain = coeff * self.gain + (1.0 - coeff) * target_gain;
        x * self.gain
    }
}

/// Sanfte Pegel-Normalisierung (AGC) mit Schutzdeckel (+14 dB) und Mindest-RMS (-45 dBFS)
/// gegen Hochziehen von Grundrauschen/Atemgeräuschen.
#[derive(Clone, Debug)]
pub struct SoftAgc {
    target_rms: f32,
    min_active_rms: f32,
    max_gain: f32,
    min_gain: f32,
    rms_sq_coeff: f32,
    gain_up_coeff: f32,
    gain_down_coeff: f32,
    rms_sq: f32,
    current_gain: f32,
}

impl SoftAgc {
    pub fn new(sample_rate: f32) -> Self {
        let sr = sample_rate.max(1000.0);
        // Ziel-RMS ca. -20 dBFS, aktiv erst ab -48 dBFS, max. +14 dB Verstärkung
        let target_rms = 10.0_f32.powf(-20.0 / 20.0);
        let min_active_rms = 10.0_f32.powf(-48.0 / 20.0);
        let max_gain = 10.0_f32.powf(14.0 / 20.0);
        let min_gain = 0.25;
        let rms_sq_coeff = (-1.0 / (0.120 * sr)).exp();
        let gain_up_coeff = (-1.0 / (0.250 * sr)).exp();
        let gain_down_coeff = (-1.0 / (0.040 * sr)).exp();

        Self {
            target_rms,
            min_active_rms,
            max_gain,
            min_gain,
            rms_sq_coeff,
            gain_up_coeff,
            gain_down_coeff,
            rms_sq: target_rms * target_rms,
            current_gain: 1.0,
        }
    }

    #[inline]
    pub fn process(&mut self, x: f32) -> f32 {
        self.rms_sq = self.rms_sq_coeff * self.rms_sq + (1.0 - self.rms_sq_coeff) * (x * x);
        let rms = self.rms_sq.sqrt();

        let target_gain = if rms < self.min_active_rms {
            // Bei Stille / leisem Grundrauschen nicht verstärken -> keine Whisper-Halluzinationen!
            1.0
        } else {
            (self.target_rms / rms).clamp(self.min_gain, self.max_gain)
        };

        let coeff = if target_gain > self.current_gain {
            self.gain_up_coeff
        } else {
            self.gain_down_coeff
        };
        self.current_gain = coeff * self.current_gain + (1.0 - coeff) * target_gain;
        soft_limit(x * self.current_gain)
    }
}

/// Vollständige `"soft"`-Sprach-DSP-Kette (DC-Blocker -> Bandpass 80–7600 Hz -> Noise Gate -> AGC/Limiter).
#[derive(Clone, Debug)]
pub struct SpeechDspChain {
    dc: DcBlocker,
    hp: Biquad,
    lp: Biquad,
    gate: SoftNoiseGate,
    agc: SoftAgc,
}

impl SpeechDspChain {
    pub fn new(sample_rate: u32) -> Self {
        let sr = (sample_rate.max(8000)) as f32;
        let lp_hz = 7600.0_f32.min(sr * 0.45);
        Self {
            dc: DcBlocker::new(sr),
            hp: Biquad::highpass(sr, 80.0, 0.7071),
            lp: Biquad::lowpass(sr, lp_hz, 0.7071),
            gate: SoftNoiseGate::new(sr, -48.0, 5.0, 80.0),
            agc: SoftAgc::new(sr),
        }
    }

    pub fn process_in_place(&mut self, samples: &mut [f32]) {
        for s in samples.iter_mut() {
            let v = self.dc.process(*s);
            let v = self.hp.process(v);
            let v = self.lp.process(v);
            let v = self.gate.process(v);
            *s = self.agc.process(v);
        }
    }
}

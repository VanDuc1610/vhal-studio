/* Shim: core Arduino-ESP32 khai báo ledc* ở header này; ở đây hàm nằm trong Arduino.h */
#pragma once
#include "Arduino.h"

typedef enum { NOTE_C, NOTE_Cs, NOTE_D, NOTE_Eb, NOTE_E, NOTE_F, NOTE_Fs, NOTE_G, NOTE_Gs, NOTE_A, NOTE_Bb, NOTE_B, NOTE_MAX } note_t;

/* Như core: tần số nốt ở quãng 8 rồi chia đôi theo quãng */
static inline uint32_t ledcWriteNote(uint8_t pin, note_t note, uint8_t octave)
{
    static const uint16_t f8[NOTE_MAX] = { 4186, 4435, 4699, 4978, 5274, 5588, 5920, 6272, 6645, 7040, 7459, 7902 };
    if (octave > 8 || note >= NOTE_MAX) return 0;
    return ledcWriteTone(pin, (uint32_t)f8[note] / (1u << (8 - octave)));
}

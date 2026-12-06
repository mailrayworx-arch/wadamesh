
// SPDX-License-Identifier: GPL-3.0-or-later
#include "WebAudio.h"

#if defined(WADA_AUDIO)

#include <SDL.h>
#include <cmath>
#include <cstdint>
#include <vector>
#include <algorithm>
#include <cstdio>

namespace {

constexpr int SAMPLE_RATE = 48000;
constexpr double PI = 3.14159265358979323846;

SDL_AudioDeviceID audioDevice = 0;

struct Note {
    int frequency;
    int duration;
};

// Original WADAMESH notification patterns
constexpr Note messageNotes[] = {
    {880, 90},
    {1318, 110}
};

constexpr Note directNotes[] = {
    {1047, 90},
    {1568, 120}
};

constexpr Note mentionNotes[] = {
    {1318, 70},
    {1760, 70},
    {2349, 130}
};

bool initAudio() {

    if (audioDevice != 0)
        return true;

    if (SDL_InitSubSystem(SDL_INIT_AUDIO) != 0) {
        fprintf(stderr,
            "[Audio] SDL init failed: %s\n",
            SDL_GetError());
        return false;
    }

    SDL_AudioSpec desired = {};

    desired.freq = SAMPLE_RATE;
    desired.format = AUDIO_S16SYS;
    desired.channels = 1;
    desired.samples = 1024;
    desired.callback = nullptr;

    audioDevice = SDL_OpenAudioDevice(
        nullptr,
        0,
        &desired,
        nullptr,
        0
    );

    if (audioDevice == 0) {
        fprintf(stderr,
            "[Audio] Open failed: %s\n",
            SDL_GetError());
        return false;
    }

    SDL_PauseAudioDevice(audioDevice, 0);

    fprintf(stderr,
        "[Audio] SDL audio initialized\n");

    return true;
}

void appendNote(
    std::vector<int16_t>& buffer,
    const Note& note,
    double amplitude
) {
    const int samples =
        SAMPLE_RATE * note.duration / 1000;

    // 5 ms fade-in and fade-out
    const int fade = SAMPLE_RATE / 200;

    for (int i = 0; i < samples; ++i) {

        double envelope = 1.0;

        if (i < fade)
            envelope = (double)i / fade;

        if (i >= samples - fade)
            envelope = std::min(
                envelope,
                (double)(samples - 1 - i) / fade
            );

        const double phase =
            2.0 * PI * note.frequency *
            i / SAMPLE_RATE;

        const double sample =
            std::sin(phase) *
            amplitude *
            envelope;

        buffer.push_back(
            static_cast<int16_t>(sample)
        );
    }
}

} // namespace

void wadaPlaySound(int slot, int volume) {

    volume = std::max(0, std::min(100, volume));

    if (volume == 0)
        return;

    if (!initAudio())
        return;

    // Do not stack overlapping notifications.
    if (SDL_GetQueuedAudioSize(audioDevice) > 0)
        return;

    const Note* notes = messageNotes;
    int count = 2;

    if (slot == 1) {
        notes = directNotes;
        count = 2;
    } else if (slot == 2) {
        notes = mentionNotes;
        count = 3;
    }

    const double amplitude =
        13000.0 * volume / 100.0;

    std::vector<int16_t> buffer;

    for (int i = 0; i < count; ++i) {
        appendNote(buffer, notes[i], amplitude);
    }

    if (SDL_QueueAudio(
            audioDevice,
            buffer.data(),
            static_cast<Uint32>(
                buffer.size() * sizeof(int16_t)
            )
        ) != 0) {

        fprintf(stderr,
            "[Audio] Queue failed: %s\n",
            SDL_GetError());
    }
}

#endif

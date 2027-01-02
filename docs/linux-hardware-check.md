# Linux hardware check · 30 December 2026

Tested revision `e7ce081` on Omarchy Linux with the laptop’s internal
microphone, speakers, PipeWire and 7,335 MiB usable RAM. The tests used
local speech models and held audio in memory only.

**Finding.** The output path worked at 40% volume. Hands-free recognition
was unreliable in this room. At 100% microphone gain, 22.7% of the samples
in one level check reached or exceeded digital full scale. Both channels
showed a strong 90 Hz component. At 20% and 25% gain, the recorded trials
showed no clipping. The results cannot separate the effects of gain,
distance, pronunciation and changing background noise.

| Guided check | Observed result |
| --- | --- |
| Hey Laddu, 25% mic gain | 0 of 3 matched |
| Hey Laddu, 20% mic gain | 1 of 1 matched at 1.984 s into the recording, before the window closed |
| Direct speech, 25% mic gain | 0 of 2 available results matched. The last result was unavailable after an interruption |
| Whisper processing of the two commands | 594 and 585 ms after recording |
| Speaker check, 40% volume | User confirmed clear sound. Preparation including stream setup took 2.87 s and playback took 3.55 s |
| Live wake monitoring | 375 frames in 12.01 s, zero overflows or triggers, 4.6% CPU, 78.2 MB RSS |
| Volume and brightness reads | Eight each, median 12.9 and 1.9 ms |
| Desktop changes | 25% → 20% → 25% volume, 70% → 65% → 70% brightness. Both returned to the exact pre-check values |

The first, automatically paced round included missed prompts and was
excluded from accuracy counts. One brightness command did match in that
round. The 25% speaker reply was marked inaudible. In the guided round
the diagnostic process peaked at 111 MB for wake tests, 169 MB for speech
recognition and 137 MB for speech playback. These are sampled active
worker figures, excluding the temporary window. The two measured speech
trials used 4.20 and 4.09 CPU seconds in 5.46 and 5.42 seconds respectively,
including four seconds of capture and both raw and filtered decoding.
The experimental low-frequency filter recovered none of the five misses.
The keyword timestamp measures time from recording start, including the
speaker's reaction time. It is not a measurement of delay after speech.

The final silent trial restored microphone gain to 100% and did not
change speaker volume. Brightness was back at 70%. Lock cancellation
worked. The screen was never locked. No audio, transcript or model
changes were retained. The regression suite passed 371 tests and skipped
two native macOS and Windows checks. No application defect was isolated
that warranted a code change.

## Paired replay

On 2 January 2027, the internal mic captured eight four-second clips at
20% gain, mono 16 kHz. No samples clipped. Gain returned to 100% after
each recording. Both revision `e05d4ad` and the revised recognizers used
the same clips in memory, offline. No command was executed. The recordings
were discarded after the comparison.

| Measure | Before | After |
| --- | ---: | ---: |
| “Hey Laddu” detected | 0/3 | 2/3 |
| False wakes on “Hey laptop” and four commands | 0/5 | 0/5 |
| Direct commands matched | 2/4 | 3/4 |
| Direct word errors | 4/14 (28.6%) | 2/14 (14.3%) |
| Commands matched after wake-mode trimming | 2/4 | 3/4 |
| Word errors after wake-mode trimming | 6/14 | 1/14 |
| Median direct decode, including model load | 579 ms | 324 ms |
| CPU time for 32 seconds of wake test input | 0.689 s | 0.645 s |
| Resident memory after wake replay | 103.8 MB | 103.9 MB |
| Peak resident memory through direct transcription | 202.1 MB | 200.0 MB |

Both modes recovered “What time is it?” and kept matching “What is the
brightness?” and “System info”. Both still missed “What is my volume?”.
Scoring ignored case, extra whitespace and final punctuation. The two
wake detections occurred 1.888 and 1.408 seconds from clip start. Silero
identified speech in all eight clips. The wake-mode command test replayed
the four commands separately through Silero capture and Whisper padding.
It did not measure complete hands-free turns.

The new settings reduce both keyword boost and threshold. A more aggressive
threshold caught all three wakes but also triggered on “Hey laptop”.
Whisper now uses a shorter window only for short, noisy commands with
moderate speech contrast. The original full window remains preferable
on clean input because short windows sometimes repeated words.

As a separate check, one synthesized greeting at five playback rates
and three start offsets yielded 9/15 detections before and 15/15 after.
Neither version triggered on 24 unrelated synthesized phrases.
Transcription matched 23/24 clean phrases and 22/24 mixed with the
ends of the mic recordings in both versions.

The mic clips helped select the settings. These small counts do not
estimate accuracy for other speakers, rooms or gain levels. In particular,
the earlier clipping at 100% gain remains a risk. Timing excludes recording
and process startup. Memory includes the replay harness and loaded
libraries. These figures describe single runs and vary with host load.

## Wake word follow-up

On 2 January 2027, the same laptop captured 16 new 3.2-second clips at
20% gain, mono 16 kHz. There was no clipping. The gain returned to 100%
after each prompt. All recordings stayed in memory and were discarded.
The test ran only the wake detector, with no command execution.

Revision `58a763d` used a keyword boost of 1.25. The new value is 0.85.
Both versions used a threshold of 0.08, 24 active paths, the same local
models and one thread per detector.

| Replay measure | Before | After |
| --- | ---: | ---: |
| “Hey Laddu” detected within the clip | 6/8 | 7/8 |
| Same clips with 1.024 s of extra silence | 7/8 | 7/8 |
| False wakes on spoken alternatives | 0/8 | 0/8 |
| Synthesized greeting at five rates and three start offsets | 15/15 | 15/15 |
| False wakes on 64 synthesized phrases | 3/64 | 0/64 |
| False wakes on 24 additional phrases at two speeds | 0/48 | 0/48 |
| Median CPU seconds for the 16 unmodified clips | 1.278 | 1.266 |
| Peak replay process RSS including test code | 96.8 MB | 96.8 MB |

The first eight clips guided initial tuning. A longer wait for the keyword
to finish pushed one detection beyond the end of a later clip. The final
choice used results from both halves, so the mic scores are tuning results.
Each clip counts once, even if it contained multiple bursts of speech.
One wake moved from 3.584 to 1.088 seconds after recording began. The
other six shared detections had unchanged timestamps. One clip still
missed. These timings include the speaker's reaction time.

The spoken alternatives included “Hey laptop” twice, “Hey lady”, “Hey
buddy”, “Hey Larry”, “Hey ladder”, “The weather is nice” and “Hello there”.
The original synthetic false wakes were “Hey ladder”, “Hey, let us go”
and “Laddu” alone. The last 48 synthetic checks used new phrases after
tuning. These short tests cannot establish a false wake rate per hour.
CPU and memory figures cover three fresh processes per version, with model
loading excluded from CPU timing. The small CPU difference is within run
variation.

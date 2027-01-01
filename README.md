# LectureCue

A local Mac app for making screencast and course narration with an existing Voicebox server. [Project site](https://cgtza2.github.io/LectureCue/)

## Setup

1. Install Python 3.11 or newer, FFmpeg and Poppler on macOS. With Homebrew, run `brew install python ffmpeg poppler`. The app also uses the system curl and SSH tools.
2. Install [Voicebox](https://github.com/jamiepine/voicebox) separately. Prepare a local Qwen3-TTS 1.7B Base voice profile using recordings you own or have permission to use. Confirm the OpenAI-compatible speech endpoint works. Keep the server bound to loopback.
3. Create `~/Library/Application Support/LectureCue/settings.json` on the Mac running LectureCue. Replace the example voice name and port with your own values. Set server to an empty string for a local server.

```json
{"voice":"MyVoice","port":17493,"server":""}
```

For a second Mac, use an SSH destination such as `user@host.local` in server. Set up key-based login and verify the host key first. The remote host needs curl. LectureCue runs curl through SSH using standard input for the script. It does not need a separate tunnel or a network-facing Voicebox port.

4. Download and extract this repository. From its directory run `python3 app.py` or open LectureCue.command. Keep Terminal open. The studio opens at a temporary loopback URL in your browser. Control-C stops the server.

## Recording a lesson

- Paste text or import a UTF-8 TXT, Markdown, DOCX or searchable PDF. Markdown is read as plain text. DOCX extraction covers the document body. Check equations, tables and page headers. Image-only PDFs require separate OCR.
- Put a blank line between slides. Choose **Prepare cues**. Longer blocks are split near sentence boundaries. Review the resulting cues before rendering.
- Render one cue to check pronunciation. Use **Render remaining** for the full sequence. Voice synthesis can be slower than playback. An active cue finishes before cancellation.
- Save a favourite clip before changing a cue, rebuilding or requesting a new take. Save script downloads a text file. The current editing session and alternate take selections are not restored automatically.
- Choose **Save as** to switch between M4A (AAC at 96 kbps, default), MP3 (128 kbps) and WAV (16-bit PCM). All use mono 48 kHz audio. Compression uses local FFmpeg with AAC and libmp3lame. Switching formats reuses the original WAV takes without synthesising the text again.
- Choose **Save narration** for a single file, or save one cue using its own button. **Export ZIP** includes the combined track and individual clips in the selected format, script text and cue-level SRT timings. Timings reflect file durations and chosen pauses, not word alignment. Review captions and synchronise them with the final edit.

## Punctuation and timing

**Lecture** is the default. It targets at least 650 ms between sentences, 420 ms at colons, semicolons and spaced dashes, and 260 ms at commas between longer phrases. **Deliberate** increases those gaps to 900, 600 and 380 ms. **Original** sends each cue in one piece for the model’s own phrasing.

Lecture and Deliberate synthesise phrases separately and add silence after accounting for quiet audio at phrase edges. This can change intonation and make the first render slower. The English punctuation rules skip common abbreviations and short list items but cannot recognise every context. Listen back before exporting. Change the preset and select **Apply pacing** or **Render remaining**. Switching between Lecture and Deliberate reuses the same phrase recordings.

**Between cues** adds a separate gap at slide boundaries. No punctuation pause is added at the end of a cue. Timings in the SRT reflect the actual rendered audio.

## Local data

The studio has no analytics or cloud speech service. It sends text to your configured Voicebox instance. Use an offline server with local models if you require fully local inference. Browser extensions, backups and server logging are controlled separately. Only import trusted documents.

Original WAV audio is cached in `~/Library/Application Support/LectureCue/audio`. Identical text and voice settings reuse the first take. Request a new take after changing a profile. To clear cached speech, first save exports and quit the app, then remove the cache folder. Keep settings, voices and course content outside the repository.

Voicebox and model weights are separate projects with their own terms. This repository includes no voice, training data or course files.

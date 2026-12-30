# Machi AI animated avatar

## Preview
Extract the ZIP and open index.html in Chrome or Edge. Choose any of the eight action buttons. Speak uses your browser's installed speech synthesis voices; it is separate from the actual Machi AI backend.

## Add to the existing project
Copy this folder (including assets, avatar.css, and avatar.js) into the static asset directory served by the Machi AI application. For example, if machi_ai/web is served as the web root, use machi_ai/web/avatar.

Add the following to the existing Human Mode page, adapting URLs to the actual static mount:

```html
<link rel="stylesheet" href="/avatar/avatar.css">
<div id="machi-character"></div>
<script src="/avatar/avatar.js"></script>
<script>
  const machiCharacter = new MachiAvatar(document.getElementById("machi-character"));
</script>
```

In human.js, use the instance from the actual chat flow:
- Microphone recording begins: machiCharacter.setState("listening")
- Request sent and waiting for an answer: machiCharacter.setState("thinking")
- Greeting: machiCharacter.setState("greeting")
- Positive feedback: machiCharacter.setState("happy")
- Explanatory gesture: machiCharacter.setState("explaining")
- Error: machiCharacter.setState("error")
- Actual speech ends / mic stops / text-only reply completes: machiCharacter.setState("idle")

When using browser TTS, wire up the real utterance before playback:

```js
const utterance = new SpeechSynthesisUtterance(actualMachiReply);
machiCharacter.bindUtterance(utterance);
speechSynthesis.speak(utterance);
```

For audio element-based TTS, use `machiCharacter.bindAudio(audioElement)`. If you already have a Web Audio AnalyserNode connected to the audio output, pass it as the optional second argument: `machiCharacter.bindAudio(audioElement, analyserNode)`. That drives mouth-open/closed frames from audio amplitude. The caller owns the audio graph.

Do not add a fake listening indicator or simulate an AI reply. Wire state changes to actual microphone, network request, model and playback lifecycle events. Keep existing chat, mic, mute, stop, subtitles and language functions intact. Reuse actual TTS rather than speaking twice.

## Limitations
This is a lightweight 2D, nine-pose sprite system with eight action states. Its 3D-look artwork is not a rigged 3D model. Breathing, blinking, waving, pose transitions, and mouth opening are approximated with frame changes and CSS transforms; speech sync without an analyser is based on playback start/end, not phonemes. Happy uses the smiling idle frames with a stronger bounce. Browser speech availability depends on installed voices and system support. No real-world emotion or intelligence is claimed. The local Windows Machi AI repository is not available here; integration has not been performed there. 

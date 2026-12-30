(function () {
  "use strict";

  const overlay = document.getElementById("human-mode");
  const stateEl = document.getElementById("human-state");
  const subtitleEl = document.getElementById("human-subtitle");
  const errorEl = document.getElementById("human-error");
  const characterRoot = document.getElementById("machi-character");
  const textForm = document.getElementById("human-text-form");
  const textInput = document.getElementById("human-text");
  const micButton = document.getElementById("human-mic");
  const muteButton = document.getElementById("human-mute");
  const stopButton = document.getElementById("human-stop");
  const languageSelect = document.getElementById("human-language");
  const subtitles = document.getElementById("human-subtitles");
  const voiceStudio = document.getElementById("voice-studio");
  const voiceStudioOpen = document.getElementById("voice-studio-open");
  const voiceStudioClose = document.getElementById("voice-studio-close");
  const voiceStudioForm = document.getElementById("voice-studio-form");
  const voicePreset = document.getElementById("voice-preset");
  const voiceSelect = document.getElementById("voice-select");
  const voiceLanguage = document.getElementById("voice-language");
  const voicePitch = document.getElementById("voice-pitch");
  const voiceSpeed = document.getElementById("voice-speed");
  const voiceVolume = document.getElementById("voice-volume");
  const pitchValue = document.getElementById("pitch-value");
  const speedValue = document.getElementById("speed-value");
  const volumeValue = document.getElementById("volume-value");
  const voicePreview = document.getElementById("voice-preview");
  const voiceReset = document.getElementById("voice-reset");
  const voiceStatus = document.getElementById("voice-status");
  let conversationId = null;
  let recorder = null;
  let chunks = [];
  let muted = false;
  let stream = null;
  let character = null;
  const VOICE_STORAGE_KEY = "machi.voice.settings.v1";
  const DEFAULT_VOICE_SETTINGS = {
    preset: "friendly",
    voiceURI: "",
    language: "en-IN",
    pitch: 0.90,
    speed: 0.95,
    volume: 1.00
  };

  function loadVoiceSettings() {
    try {
      return {...DEFAULT_VOICE_SETTINGS, ...JSON.parse(localStorage.getItem(VOICE_STORAGE_KEY) || "{}")};
    } catch (_) {
      return {...DEFAULT_VOICE_SETTINGS};
    }
  }

  let voiceSettings = loadVoiceSettings();

  function populateVoices() {
    if (!("speechSynthesis" in window)) {
      voiceSelect.innerHTML = '<option value="">No browser voices available</option>';
      voiceStatus.textContent = "Web Speech synthesis is unavailable.";
      return;
    }
    const voices = window.speechSynthesis.getVoices();
    voiceSelect.innerHTML = "";
    if (!voices.length) {
      voiceSelect.innerHTML = '<option value="">System voices loading...</option>';
      return;
    }
    voices.forEach((voice, index) => {
      const option = document.createElement("option");
      option.value = voice.voiceURI || `voice-${index}`;
      option.textContent = `${voice.name} · ${voice.lang}${voice.default ? " · Default" : ""}`;
      voiceSelect.appendChild(option);
    });
    if (voiceSettings.voiceURI) {
      voiceSelect.value = voiceSettings.voiceURI;
    } else {
      const youngMale = voices.find(voice =>
        /male|david|mark|ravi|valluvar/i.test(`${voice.name} ${voice.voiceURI}`)
      );
      if (youngMale) voiceSelect.value = youngMale.voiceURI;
    }
  }

  function syncVoiceControls() {
    voicePreset.value = voiceSettings.preset || "custom";
    voiceLanguage.value = voiceSettings.language || "en-IN";
    voicePitch.value = String(voiceSettings.pitch);
    voiceSpeed.value = String(voiceSettings.speed);
    voiceVolume.value = String(Math.round(voiceSettings.volume * 100));
    pitchValue.value = Number(voiceSettings.pitch).toFixed(2);
    speedValue.value = Number(voiceSettings.speed).toFixed(2);
    volumeValue.value = `${Math.round(voiceSettings.volume * 100)}%`;
  }

  function saveVoiceSettings() {
    voiceSettings = {
      preset: voicePreset.value,
      voiceURI: voiceSelect.value,
      language: voiceLanguage.value,
      pitch: Number(voicePitch.value),
      speed: Number(voiceSpeed.value),
      volume: Number(voiceVolume.value) / 100
    };
    localStorage.setItem(VOICE_STORAGE_KEY, JSON.stringify(voiceSettings));
    languageSelect.value = voiceSettings.language;
    voiceStatus.textContent = "Voice settings saved.";
  }

  function setState(state) {
    stateEl.textContent = state.toUpperCase();
    overlay.dataset.state = state;
    if (character) character.setState(state);
  }

  function showError(message) {
    errorEl.textContent = message;
    errorEl.hidden = false;
  }

  function loadAsset(path) {
    return new Promise((resolve, reject) => {
      const existing = document.querySelector(`link[href="${path}"], script[src="${path}"]`);
      if (existing) {
        resolve();
        return;
      }
      if (path.endsWith(".css")) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = path;
        link.onload = resolve;
        link.onerror = () => reject(new Error("Animated character stylesheet could not be loaded."));
        document.head.appendChild(link);
      } else {
        const script = document.createElement("script");
        script.src = path;
        script.onload = resolve;
        script.onerror = () => reject(new Error("Animated character script could not be loaded."));
        document.body.appendChild(script);
      }
    });
  }

  async function ensureCharacter() {
    if (character) return character;
    await loadAsset("/avatar/avatar.css");
    await loadAsset("/avatar/avatar.js");
    if (typeof window.MachiAvatar !== "function") {
      throw new Error("The animated character asset is unavailable.");
    }
    character = new window.MachiAvatar(characterRoot, {
      sheetURL: "/avatar/assets/poses.png",
      portraitURL: "/avatar/assets/avatar.png"
    });
    return character;
  }

  async function api(path, options = {}) {
    const response = await fetch(path, options);
    const body = await response.json().catch(() => ({error: response.statusText}));
    if (!response.ok) throw new Error(body.error || `HTTP ${response.status}`);
    return body;
  }

  async function ensureConversation() {
    if (conversationId) return;
    const result = await api("/api/conversations", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({title: "Human Mode"})
    });
    conversationId = result.conversation_id;
  }


  async function sendText(message) {
    errorEl.hidden = true;
    await ensureConversation();
    setState("thinking");
    let response;
    try {
      response = await fetch("/api/chat", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          conversation_id: conversationId,
          message,
          language: languageSelect.value
        })
      });
    } catch (error) {
      showError(error.message);
      setState("error");
      throw error;
    }
    if (!response.ok) {
      showError(`Chat HTTP ${response.status}`);
      setState("error");
      throw new Error(`Chat HTTP ${response.status}`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let answer = "";
    let completed = false;
    const parser = window.MachiSseParser.create(data => {
      if (data.done) {
        completed = true;
        return;
      }
      if (data.error) throw new Error(data.error);
      if (data.status === "completed") {
        answer = formatToolResult(data);
      } else if (data.status) {
        throw new Error(data.message || "Tool request requires attention");
      } else if (data.content) {
        answer += data.content;
      }
    });
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      parser.push(decoder.decode(value, {stream: true}));
      if (completed) break;
    }
    parser.push(decoder.decode());
    parser.finish();
    if (!completed) throw new Error("Incomplete SSE response");
    if (!answer) throw new Error("MACHI returned no text response");
    speak(answer);
  }

  function formatToolResult(result) {
    const data = result.data || {};
    if (typeof data.content === "string") return `${result.message}\n${data.content}`;
    if (typeof data.output === "string") return `${result.message}\n${data.output}`;
    if (typeof data.preview_url === "string") {
      return `${result.message}\nPreview: ${data.preview_url}\nProject: ${data.project_path}`;
    }
    return result.message;
  }

  function speak(text) {
    if (muted || !("speechSynthesis" in window)) {
      setState("idle");
      return;
    }
    window.speechSynthesis.cancel();
    stopListening();
    const utterance = new SpeechSynthesisUtterance(text);
    const language = voiceSettings.language || languageSelect.value;
    utterance.lang = language;
    const voices = window.speechSynthesis.getVoices();
    const voice = voices.find(item => item.voiceURI === voiceSettings.voiceURI)
      || voices.find(item => item.lang === language)
      || voices.find(item => item.lang.startsWith(language.slice(0, 2)));
    if (voice) utterance.voice = voice;
    utterance.pitch = voiceSettings.pitch;
    utterance.rate = voiceSettings.speed;
    utterance.volume = voiceSettings.volume;
    if (character) {
      character.bindUtterance(utterance);
    }
    utterance.onstart = () => setState("speaking");
    utterance.onend = () => setState("idle");
    utterance.onerror = () => {
      showError("Synthetic speech is unavailable.");
      setState("error");
    };
    const lower = text.toLowerCase();
    if (/(\bhi\b|vanakkam|hello|hai)\b/.test(lower)) {
      setState("greeting");
    } else if (/\b(great|good|nice|thanks|thank you|excellent)\b/.test(lower)) {
      setState("happy");
    } else if (text.length > 260 || /\b(here is|steps|first|second|explain|because)\b/.test(lower)) {
      setState("explaining");
    }
    subtitleEl.textContent = subtitles.checked ? text : "";
    window.speechSynthesis.speak(utterance);
    window.setTimeout(() => {
      if (overlay.dataset.state === "thinking" && !window.speechSynthesis.speaking) {
        setState("idle");
      }
    }, 1500);
  }

  async function startListening() {
    try {
      const status = await api("/api/human/status");
      const three = status.three || {};
      subtitleEl.textContent = three.available
        ? "3D character ready."
        : "Text fallback ready · 2D character · rigged 3D model not present";
      if (!status.stt.available) {
        showError("Local speech-to-text is unavailable. Use text fallback.");
        setState("idle");
        return;
      }
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = event => chunks.push(event.data);

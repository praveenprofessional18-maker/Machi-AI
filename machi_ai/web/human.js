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

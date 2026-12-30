(function (global) {
  'use strict';
  const SEQUENCES = {
    idle: [[0, 2800], [1, 130], [0, 3500], [1, 120]],
    listening: [[3, 1500], [3, 1800]],
    thinking: [[4, 1700]],
    speaking: [[2, 190], [0, 110], [2, 130], [0, 180]],
    greeting: [[5, 180], [6, 200], [5, 180], [6, 200], [5, 550]],
    happy: [[0, 1500], [1, 120], [0, 1400]],
    explaining: [[7, 650], [2, 200], [0, 170], [7, 850]],
    error: [[8, 1800]]
  };
  const scriptURL = typeof document !== 'undefined' && document.currentScript ? document.currentScript.src : null;
  function asset(name) { return scriptURL ? new URL('assets/' + name, scriptURL).href : 'assets/' + name; }
  class MachiAvatar {
    constructor(root, options = {}) {
      if (!root || typeof root.append !== 'function') throw new TypeError('An avatar container is required.');
      this.root = root;
      this.options = options;
      this.sprite = document.createElement('div');
      this.sprite.className = 'machi-avatar__sprite';
      this.sprite.setAttribute('aria-hidden', 'true');
      this.root.classList.add('machi-avatar');
      this.root.setAttribute('role', 'img');
      this.root.replaceChildren(this.sprite);
      this.state = 'idle';
      this.frame = 0;
      this.timer = null;
      this.audioRAF = null;
      this.audioCleanup = null;
      this.speechCleanup = null;
      this.destroyed = false;
      this.ready = false;
      this._onVisibility = () => {
        if (document.hidden) {
          this._stopTimer();
        } else if (!this.destroyed) {
          this.setState(this.state);
        }
      };
      document.addEventListener("visibilitychange", this._onVisibility);
      this.motion = global.matchMedia ? global.matchMedia('(prefers-reduced-motion: reduce)') : {matches:false};
      this.sheet = new Image();
      this.sheet.onload = () => {
        if (this.destroyed) return;
        this.ready = true;
        this.root.style.setProperty('--machi-frame-ratio', (this.sheet.naturalWidth / 3) + ' / ' + (this.sheet.naturalHeight / 3));
        this.sprite.style.backgroundImage = 'url("' + this.sheet.src + '")';
        this.sprite.style.backgroundSize = '300% 300%';
        this._show(this.frame);
      };
      this.sheet.onerror = () => { if (!this.destroyed) this.root.dataset.assetError = 'true'; };
      this.sheet.src = options.sheetURL || asset('poses.png');
      this.sprite.style.backgroundImage = 'url("' + (options.portraitURL || asset('avatar.png')) + '")';
      this._onEvent = (e) => { if (e.detail && e.detail.state) this.setState(e.detail.state); };
      this.root.addEventListener('machi:state', this._onEvent);
      this.setState('idle');
    }
    _show(frame) {
      this.frame = frame;
      this.root.dataset.frame = String(frame);
      if (this.ready) this.sprite.style.backgroundPosition = (frame % 3) * 50 + '% ' + Math.floor(frame / 3) * 50 + '%';
    }
    _stopTimer() { if (this.timer !== null) clearTimeout(this.timer); this.timer = null; }
    setState(state) {
      if (this.destroyed) return false;
      if (!Object.hasOwn(SEQUENCES, state)) return false;
      this._stopTimer();
      this.state = state;
      this.root.dataset.state = state;
      this.root.setAttribute('aria-label', 'Machi AI avatar: ' + state);
      this.root.dispatchEvent(new CustomEvent('machi:statechange', {detail: {state}}));
      let index = 0;
      const sequence = SEQUENCES[state];
      const tick = () => {
        if (this.destroyed || this.state !== state) return;
        const [frame, delay] = sequence[index];
        this._show(frame);
        index = (index + 1) % sequence.length;
        this.timer = setTimeout(tick, delay);
      };
      if (this.motion.matches) this._show(sequence[0][0]);
      else tick();
      return true;
    }
    // Call with your existing SpeechSynthesisUtterance before speechSynthesis.speak().
    bindUtterance(utterance) {
      if (!utterance || typeof utterance.addEventListener !== 'function') throw new TypeError('Speech utterance required.');
      if (this.speechCleanup) this.speechCleanup();
      const onStart = () => { if (!this.destroyed) this.setState('speaking'); };
      const onEnd = () => { if (!this.destroyed) this.setState('idle'); clean(); };
      const onError = () => { if (!this.destroyed) this.setState('error'); clean(); };
      const clean = () => {
        utterance.removeEventListener('start', onStart);
        utterance.removeEventListener('end', onEnd);
        utterance.removeEventListener('error', onError);
        if (this.speechCleanup === clean) this.speechCleanup = null;
      };
      utterance.addEventListener('start', onStart);
      utterance.addEventListener('end', onEnd);
      utterance.addEventListener('error', onError);
      this.speechCleanup = clean;
      return clean;
    }
    // Use actual audio amplitude from an existing AnalyserNode for mouth movement.
    // The caller owns its AudioContext and audio stream.
    bindAudio(audio, analyser = null) {
      if (this.audioCleanup) this.audioCleanup();
      const levels = analyser ? new Uint8Array(analyser.fftSize) : null;
      const stop = () => {
        if (this.audioRAF !== null) cancelAnimationFrame(this.audioRAF);
        this.audioRAF = null;
      };
      const loop = () => {
        if (this.destroyed || audio.paused || audio.ended) return;
        analyser.getByteTimeDomainData(levels);
        let sum = 0; for (const v of levels) sum += ((v - 128) / 128) ** 2;
        const loudness = Math.sqrt(sum / levels.length);
        if (!this.motion.matches) this._show(loudness > .025 ? 2 : 0);
        this.audioRAF = requestAnimationFrame(loop);
      };
      const start = () => {
        stop();
        this.setState('speaking');
        if (analyser) { this._stopTimer(); loop(); }
      };
      const end = () => { stop(); this.setState('idle'); };
      const fail = () => { stop(); this.setState('error'); };
      const handlers = [['playing',start],['pause',end],['ended',end],['error',fail]];
      for (const [name, fn] of handlers) audio.addEventListener(name,fn);
      this.audioCleanup = () => { stop(); for (const [name,fn] of handlers) audio.removeEventListener(name,fn); this.audioCleanup = null; };
      if (!audio.paused && !audio.ended) start();
      return this.audioCleanup;
    }
    destroy() {
      this.destroyed = true;
      this._stopTimer();
      document.removeEventListener("visibilitychange", this._onVisibility);
      if (this.speechCleanup) this.speechCleanup();
      if (this.audioCleanup) this.audioCleanup();
      this.root.removeEventListener('machi:state', this._onEvent);
      this.root.replaceChildren();
    }
  }
  global.MachiAvatar = MachiAvatar;
})(window);

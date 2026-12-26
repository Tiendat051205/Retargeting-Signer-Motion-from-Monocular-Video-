// Clip playback is independent of the page and of the text-to-gloss backend.
// This local import also lets Node test the real Three.js mixer without npm.
import { LoopOnce } from '../vendor/three/build/three.module.js';

export class SignPlayer {
  constructor(mixer, clips, onStateChange = () => {}) {
    if (!clips.length) throw new Error('Mô hình không chứa chuyển động.');
    this.mixer = mixer;
    this.clips = new Map(clips.map((clip) => [clip.name, clip]));
    this.onStateChange = onStateChange;
    this.speed = 1;
    this.queue = [];
    this.index = -1;
    this.state = 'idle';
    this.currentAction = null;
    this._idleClip = clips[0];
    this._onFinished = (event) => {
      if (event.action !== this.currentAction || this.state !== 'playing') return;
      if (this.index + 1 < this.queue.length) {
        this.index += 1;
        this._playCurrent();
      } else {
        this.state = 'finished';
        this._emit();
      }
    };
    this.mixer.addEventListener('finished', this._onFinished);
    this._showNeutralPose();
  }

  _showNeutralPose() {
    this.mixer.stopAllAction();
    this.mixer.timeScale = this.speed;
    const idle = this.mixer.clipAction(this._idleClip);
    idle.reset().setLoop(LoopOnce, 1);
    idle.clampWhenFinished = true;
    idle.play();
    idle.paused = true;
    this.mixer.update(0);
  }

  _emit() {
    this.onStateChange({
      state: this.state,
      index: this.index,
      sequence: this.queue.map((entry) => ({ ...entry })),
      current: this.queue[this.index] || null,
    });
  }

  _playCurrent() {
    this.mixer.stopAllAction();
    const clip = this.clips.get(this.queue[this.index].clip);
    this.currentAction = this.mixer.clipAction(clip);
    this.currentAction.reset().setLoop(LoopOnce, 1);
    this.currentAction.clampWhenFinished = true;
    this.currentAction.setEffectiveWeight(1).setEffectiveTimeScale(1).play();
    this.mixer.timeScale = this.speed;
    this.mixer.update(0);
    this.state = 'playing';
    this._emit();
  }

  playSequence(sequence) {
    if (!Array.isArray(sequence) || !sequence.length) {
      throw new Error('Chuỗi ký hiệu đang trống.');
    }
    for (const entry of sequence) {
      if (!this.clips.has(entry.clip)) {
        throw new Error(`Mô hình chưa có chuyển động ${entry.clip}.`);
      }
    }
    // Replace the whole queue: a new request never leaves old clips waiting.
    this.queue = sequence.map((entry) => ({ ...entry }));
    this.index = 0;
    this._playCurrent();
  }

  pause() {
    if (this.state !== 'playing') return;
    this.mixer.timeScale = 0;
    this.state = 'paused';
    this._emit();
  }

  resume() {
    if (this.state !== 'paused') return;
    this.mixer.timeScale = this.speed;
    this.state = 'playing';
    this._emit();
  }

  stop() {
    this.queue = [];
    this.index = -1;
    this.currentAction = null;
    this.state = 'idle';
    this._showNeutralPose();
    this._emit();
  }

  setSpeed(speed) {
    if (!Number.isFinite(speed) || speed < 0.25 || speed > 2) {
      throw new Error('Tốc độ phải nằm trong khoảng 0.25–2.');
    }
    this.speed = speed;
    this.mixer.timeScale = this.state === 'paused' ? 0 : speed;
    this._emit();
  }

  getProgress() {
    if (!this.queue.length) return { elapsed: 0, total: 0, fraction: 0 };
    const durations = this.queue.map((entry) => this.clips.get(entry.clip).duration);
    const total = durations.reduce((sum, duration) => sum + duration, 0);
    const before = durations.slice(0, this.index).reduce((sum, duration) => sum + duration, 0);
    const elapsed = this.state === 'finished'
      ? total : before + Math.min(this.currentAction?.time || 0, durations[this.index]);
    return { elapsed, total, fraction: total ? Math.min(1, elapsed / total) : 0 };
  }

  dispose() {
    this.mixer.removeEventListener('finished', this._onFinished);
    this.mixer.stopAllAction();
  }
}

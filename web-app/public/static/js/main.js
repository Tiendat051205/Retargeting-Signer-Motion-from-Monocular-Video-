import { createAvatar } from './avatar.js';
import { SignPlayer } from './player.js';

const config = JSON.parse(document.getElementById('app-config').textContent);
const byId = (id) => document.getElementById(id);
const input = byId('text-input');
const form = byId('translate-form');
const errorBox = byId('form-error');
const submit = byId('submit-button');
const pause = byId('pause-button');
const stop = byId('stop-button');
const sequenceList = byId('sequence-list');
let player = null;
let avatar = null;
let catalog = [];
let requestVersion = 0;
let requestController = null;
let ready = false;
const defaultPipelineDescription = byId('pipeline-description').textContent;

function showError(message = '') {
  errorBox.textContent = message;
  errorBox.hidden = !message;
  input.setAttribute('aria-invalid', message ? 'true' : 'false');
}

function displayPipeline(result) {
  byId('pipeline-text').textContent = result?.normalized_text || input.value.trim() || '—';
  byId('pipeline-gloss').textContent = result?.sequence?.map((item) => item.gloss).join(' → ') || '—';
  byId('pipeline-clip').textContent = result?.sequence?.map((item) => item.clip).join(' → ') || '—';
}

function renderSequence(sequence) {
  sequenceList.replaceChildren();
  byId('sequence-count').textContent = sequence.length ? `${sequence.length} ký hiệu` : 'Chưa có chuỗi';
  if (!sequence.length) {
    const empty = document.createElement('li');
    empty.className = 'empty-state';
    empty.textContent = 'Chọn một từ rồi nhấn chuyển để bắt đầu.';
    sequenceList.append(empty);
    return;
  }
  sequence.forEach((entry, index) => {
    const item = document.createElement('li');
    item.className = 'sequence-item';
    const number = document.createElement('span');
    number.className = 'sequence-number';
    number.textContent = String(index + 1).padStart(2, '0');
    const word = document.createElement('span');
    word.textContent = entry.input;
    item.append(number, word);
    sequenceList.append(item);
  });
}

function updatePlayerState(snapshot) {
  const { state, current, index, sequence } = snapshot;
  const active = state === 'playing' || state === 'paused';
  pause.disabled = !active;
  stop.disabled = !active && state !== 'finished';
  byId('pause-label').textContent = state === 'paused' ? 'Tiếp tục' : 'Tạm dừng';
  pause.setAttribute('aria-label', state === 'paused' ? 'Tiếp tục phát' : 'Tạm dừng phát');
  const messages = { idle: 'Sẵn sàng biểu đạt', playing: 'Đang phát ký hiệu', paused: 'Đã tạm dừng', finished: 'Đã hoàn thành chuỗi' };
  byId('playback-status').textContent = messages[state];
  byId('current-word').textContent = current?.input || 'Sẵn sàng';
  byId('current-position').textContent = current
    ? `${String(index + 1).padStart(2, '0')} / ${String(sequence.length).padStart(2, '0')} ký hiệu`
    : 'Chọn từ để bắt đầu';
  document.querySelector('.current-sign-label').textContent = state === 'finished'
    ? 'KÝ HIỆU VỪA PHÁT' : active ? 'ĐANG BIỂU ĐẠT' : 'AVATAR CỦA BẠN';
  sequenceList.querySelectorAll('.sequence-item').forEach((item, itemIndex) => {
    item.classList.toggle('current', active && itemIndex === index);
    item.classList.toggle('completed', state === 'finished' || (active && itemIndex < index));
  });
  document.querySelectorAll('.sign-chip').forEach((button) => {
    button.classList.toggle('selected', active && button.dataset.clip === current?.clip);
  });
}

function formatTime(seconds, roundUp = false) {
  const rounded = Math.max(0, roundUp ? Math.ceil(seconds) : Math.floor(seconds));
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, '0')}`;
}

function updateProgress() {
  if (!player) return;
  const { elapsed, total, fraction } = player.getProgress();
  byId('progress-fill').style.width = `${fraction * 100}%`;
  byId('playback-progress').setAttribute('aria-valuenow', String(Math.round(fraction * 100)));
  byId('playback-time').textContent = `${formatTime(elapsed, player.state === 'finished')} / ${formatTime(total, true)}`;
}

function invalidateInput() {
  requestVersion += 1;
  requestController?.abort();
  player?.stop();
  showError();
  renderSequence([]);
  displayPipeline(null);
  byId('pipeline-description').textContent = defaultPipelineDescription;
  byId('character-count').textContent = `${input.value.length} / 500`;
  submit.disabled = !ready;
  submit.querySelector('span').textContent = 'Chuyển thành ký hiệu';
}

function submitExample(text) {
  input.value = text;
  invalidateInput();
  form.requestSubmit();
}

function buildLibrary() {
  const container = byId('quick-signs');
  container.replaceChildren();
  catalog.forEach((sign, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'sign-chip';
    button.dataset.clip = sign.clip;
    button.disabled = !ready;
    const number = document.createElement('span');
    number.textContent = String(index + 1).padStart(2, '0');
    number.setAttribute('aria-hidden', 'true');
    const word = document.createElement('span');
    word.textContent = sign.input;
    button.append(number, word);
    button.addEventListener('click', () => submitExample(sign.input));
    container.append(button);
  });
  byId('catalog-count').textContent = String(catalog.length).padStart(2, '0');
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!ready) return;
  const version = ++requestVersion;
  requestController?.abort();
  requestController = new AbortController();
  player.stop();
  showError();
  renderSequence([]);
  displayPipeline(null);
  if (!input.value.trim()) {
    showError('Bạn chưa nhập từ hoặc cụm từ.');
    input.focus();
    return;
  }
  submit.disabled = true;
  submit.querySelector('span').textContent = 'Đang xử lý…';
  try {
    const response = await fetch(config.translateUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: input.value }),
      signal: requestController.signal,
    });
    const result = await response.json();
    if (version !== requestVersion) return;
    displayPipeline(result);
    if (!response.ok || !result.playable) {
      showError(result.message || 'Chưa thể chuyển nội dung này thành ký hiệu.');
      if (result.unknown?.length) {
        byId('pipeline-description').textContent = `Chưa có dữ liệu cho: ${result.unknown.join(', ')}. Chuỗi chưa được phát.`;
      }
      return;
    }
    byId('pipeline-description').textContent = 'Văn bản được chuẩn hóa, tra nhãn gloss và chọn chuyển động tương ứng trong thư viện.';
    renderSequence(result.sequence);
    player.playSequence(result.sequence);
  } catch (error) {
    if (error.name !== 'AbortError' && version === requestVersion) {
      showError('Không thể xử lý yêu cầu. Kiểm tra máy chủ Flask rồi thử lại.');
      console.error(error);
    }
  } finally {
    if (version === requestVersion) {
      submit.disabled = !ready;
      submit.querySelector('span').textContent = 'Chuyển thành ký hiệu';
    }
  }
});

input.addEventListener('input', invalidateInput);
input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
    event.preventDefault();
    form.requestSubmit();
  }
});
byId('play-all').addEventListener('click', () => submitExample(catalog.map((item) => item.input).join(', ')));
pause.addEventListener('click', () => player?.state === 'paused' ? player.resume() : player?.pause());
stop.addEventListener('click', () => {
  requestVersion += 1;
  requestController?.abort();
  player?.stop();
});
byId('speed-select').addEventListener('change', (event) => player?.setSpeed(Number(event.target.value)));
byId('retry-model').addEventListener('click', () => location.reload());
for (const [id, view] of [['front-view', 'front'], ['angle-view', 'angle']]) {
  byId(id).addEventListener('click', () => {
    avatar?.setView(view);
    for (const button of document.querySelectorAll('.view-button')) {
      const selected = button.id === id;
      button.classList.toggle('active', selected);
      button.setAttribute('aria-pressed', String(selected));
    }
  });
}

async function initialize() {
  invalidateInput();
  try {
    const [catalogResult, avatarResult] = await Promise.allSettled([
      fetch(config.catalogUrl).then((response) => {
        if (!response.ok) throw new Error('Không tải được thư viện ký hiệu.');
        return response.json();
      }),
      createAvatar(byId('avatar-stage'), config.modelUrl, (percent) => {
        byId('loading-message').textContent = `Đang tải avatar… ${percent}%`;
      }),
    ]);
    if (avatarResult.status === 'fulfilled') avatar = avatarResult.value;
    if (catalogResult.status === 'rejected') throw catalogResult.reason;
    if (avatarResult.status === 'rejected') throw avatarResult.reason;
    catalog = catalogResult.value.signs;
    const clipNames = new Set(avatar.clips.map((clip) => clip.name));
    for (const sign of catalog) {
      if (!clipNames.has(sign.clip)) throw new Error(`Thiếu chuyển động ${sign.clip} trong mô hình.`);
    }
    player = new SignPlayer(avatar.mixer, avatar.clips, updatePlayerState);
    player.setSpeed(Number(byId('speed-select').value));
    avatar.onFrame = updateProgress;
    ready = true;
    buildLibrary();
    submit.disabled = false;
    byId('play-all').disabled = false;
    byId('model-loading').hidden = true;
    byId('model-status').textContent = 'Avatar đã sẵn sàng';
    byId('model-dot').classList.add('ready');
  } catch (error) {
    player?.dispose();
    avatar?.dispose();
    console.error(error);
    byId('model-status').textContent = 'Chưa tải được avatar';
    byId('model-dot').classList.add('failed');
    byId('model-loading').hidden = false;
    byId('loading-message').textContent = 'Không tải được avatar 3D. Hãy dùng trình duyệt hỗ trợ WebGL và thử tải lại.';
    byId('model-loading').querySelector('.spinner').hidden = true;
    byId('retry-model').hidden = false;
  }
}

window.addEventListener('pagehide', () => {
  requestController?.abort();
  player?.dispose();
  avatar?.dispose();
}, { once: true });

initialize();

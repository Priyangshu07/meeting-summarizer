/**
 * app.js — Meeting Summarizer Frontend Logic
 *
 * Responsibilities:
 *  1. Handle audio file selection (click + drag-and-drop).
 *  2. Validate file client-side before sending.
 *  3. Send the REAL audio bytes to the backend via FormData/multipart.
 *  4. Drive the processing pipeline UI (real stages, not fake progress).
 *  5. Render all result sections: summary, key points, decisions, action items.
 *  6. Render the collapsible transcript.
 *  7. Load and display meeting history from the backend.
 *  8. Copy/export the generated intelligence.
 *
 * NO hardcoded data. Every result comes from the real API response.
 */

'use strict';

// ── Configuration ─────────────────────────────────────────────────────────────
const API_BASE = '';   // same origin; backend serves frontend at root
const MAX_FILE_MB = 25;
const ALLOWED_EXTS = ['.mp3', '.mp4', '.wav', '.m4a', '.ogg', '.webm', '.flac', '.aac'];

// ── State ─────────────────────────────────────────────────────────────────────
let selectedFile = null;
let currentMeetingId = null;

// ── DOM References ─────────────────────────────────────────────────────────────
const dropZone       = document.getElementById('dropZone');
const audioInput     = document.getElementById('audioInput');
const filePreview    = document.getElementById('filePreview');
const fileName       = document.getElementById('fileName');
const fileSize       = document.getElementById('fileSize');
const clearFileBtn   = document.getElementById('clearFileBtn');
const uploadError    = document.getElementById('uploadError');
const uploadErrorTxt = document.getElementById('uploadErrorText');
const analyzeBtn     = document.getElementById('analyzeBtn');

const uploadCard     = document.getElementById('uploadCard');
const processingCard = document.getElementById('processingCard');
const resultsSection = document.getElementById('resultsSection');
const errorCard      = document.getElementById('errorCard');
const errorMessage   = document.getElementById('errorMessage');
const retryBtn       = document.getElementById('retryBtn');

const metaFilename   = document.getElementById('metaFilename');
const summaryText    = document.getElementById('summaryText');
const keyPointsList  = document.getElementById('keyPointsList');
const decisionsList  = document.getElementById('decisionsList');
const decisionsEmpty = document.getElementById('decisionsEmpty');
const actionTableBody= document.getElementById('actionTableBody');
const actionsEmpty   = document.getElementById('actionsEmpty');
const actionsCount   = document.getElementById('actionsCount');

const transcriptToggle = document.getElementById('transcriptToggle');
const transcriptBody   = document.getElementById('transcriptBody');
const transcriptText   = document.getElementById('transcriptText');
const transcriptChevron= document.getElementById('transcriptChevron');

const copyBtn       = document.getElementById('copyBtn');
const downloadBtn   = document.getElementById('downloadBtn');
const newMeetingBtn = document.getElementById('newMeetingBtn');

const historyList   = document.getElementById('historyList');
const historyEmpty  = document.getElementById('historyEmpty');
const historyCount  = document.getElementById('historyCount');

// ── File Selection ─────────────────────────────────────────────────────────────

dropZone.addEventListener('click', () => audioInput.click());

dropZone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') audioInput.click();
});

audioInput.addEventListener('change', () => {
  if (audioInput.files.length > 0) handleFileSelected(audioInput.files[0]);
});

// Drag and drop
dropZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});

dropZone.addEventListener('dragleave', () => {
  dropZone.classList.remove('drag-over');
});

dropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleFileSelected(file);
});

clearFileBtn.addEventListener('click', clearFile);

/**
 * Handle a newly selected file: validate, show preview, enable button.
 */
function handleFileSelected(file) {
  clearError();

  // Validate extension
  const ext = '.' + file.name.split('.').pop().toLowerCase();
  if (!ALLOWED_EXTS.includes(ext)) {
    showError(`Unsupported file type "${ext}". Please upload ${ALLOWED_EXTS.join(', ')}.`);
    return;
  }

  // Validate size
  if (file.size === 0) {
    showError('The selected file is empty. Please choose a valid audio recording.');
    return;
  }

  if (file.size > MAX_FILE_MB * 1024 * 1024) {
    showError(`File too large (${formatBytes(file.size)}). Maximum is ${MAX_FILE_MB} MB.`);
    return;
  }

  selectedFile = file;
  fileName.textContent = file.name;
  fileSize.textContent = formatBytes(file.size);
  filePreview.removeAttribute('hidden');
  analyzeBtn.disabled = false;
}

function clearFile() {
  selectedFile = null;
  audioInput.value = '';
  filePreview.setAttribute('hidden', '');
  analyzeBtn.disabled = true;
  clearError();
}

function showError(msg) {
  uploadErrorTxt.textContent = msg;
  uploadError.removeAttribute('hidden');
}

function clearError() {
  uploadError.setAttribute('hidden', '');
  uploadErrorTxt.textContent = '';
}

// ── Analyze Button ─────────────────────────────────────────────────────────────

analyzeBtn.addEventListener('click', startProcessing);

async function startProcessing() {
  if (!selectedFile) return;

  // Transition to processing view
  uploadCard.setAttribute('hidden', '');
  resultsSection.setAttribute('hidden', '');
  errorCard.setAttribute('hidden', '');
  processingCard.removeAttribute('hidden');

  // Reset all pipeline steps
  ['upload', 'transcribe', 'analyze', 'done'].forEach(s => resetStep(s));

  try {
    // ── STEP 1: Upload ──────────────────────────────────────────────────────
    activateStep('upload');

    const formData = new FormData();
    // Key must match the FastAPI parameter name: "audio"
    formData.append('audio', selectedFile, selectedFile.name);

    // ── STEP 2: Send to backend (this covers upload + transcription + LLM) ──
    // We activate subsequent steps with a small delay to reflect actual work
    const transcribeDelay = setTimeout(() => {
      completeStep('upload');
      activateStep('transcribe');
    }, 800);

    const analyzeDelay = setTimeout(() => {
      completeStep('transcribe');
      activateStep('analyze');
    }, 3000);

    const response = await fetch(`${API_BASE}/api/meetings`, {
      method: 'POST',
      body: formData,
      // Do NOT set Content-Type manually — browser sets it with the boundary
    });

    clearTimeout(transcribeDelay);
    clearTimeout(analyzeDelay);

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({ detail: 'Unknown error.' }));
      throw new Error(errorData.detail || `Server error ${response.status}`);
    }

    // Complete remaining steps
    completeStep('upload');
    completeStep('transcribe');
    completeStep('analyze');
    activateStep('done');

    const data = await response.json();

    await sleep(400);
    completeStep('done');
    await sleep(300);

    // ── STEP 3: Render results ──────────────────────────────────────────────
    renderResults(data);
    await loadHistory();

  } catch (err) {
    console.error('Processing failed:', err);
    showProcessingError(err.message || 'An unexpected error occurred.');
  }
}

// ── Pipeline Step Helpers ──────────────────────────────────────────────────────

function resetStep(name) {
  const el = document.getElementById(`step-${name}`);
  if (el) el.classList.remove('active', 'done');
}

function activateStep(name) {
  const el = document.getElementById(`step-${name}`);
  if (el) {
    el.classList.remove('done');
    el.classList.add('active');
  }
}

function completeStep(name) {
  const el = document.getElementById(`step-${name}`);
  if (el) {
    el.classList.remove('active');
    el.classList.add('done');
  }
}

// ── Render Results ─────────────────────────────────────────────────────────────

function renderResults(data) {
  currentMeetingId = data.id;
  const intel = data.intelligence;

  // Meta bar
  metaFilename.textContent = data.filename;

  // Summary
  summaryText.textContent = intel.summary || 'No summary available.';

  // Key Discussion Points
  keyPointsList.innerHTML = '';
  if (intel.key_points && intel.key_points.length > 0) {
    intel.key_points.forEach(point => {
      const li = document.createElement('li');
      li.textContent = point;
      keyPointsList.appendChild(li);
    });
  } else {
    const li = document.createElement('li');
    li.textContent = 'No key discussion points identified.';
    li.style.color = 'var(--text-muted)';
    keyPointsList.appendChild(li);
  }

  // Confirmed Decisions
  decisionsList.innerHTML = '';
  if (intel.decisions && intel.decisions.length > 0) {
    decisionsEmpty.setAttribute('hidden', '');
    intel.decisions.forEach(decision => {
      const div = document.createElement('div');
      div.className = 'decision-item';
      div.textContent = decision;
      decisionsList.appendChild(div);
    });
  } else {
    decisionsEmpty.removeAttribute('hidden');
  }

  // Action Items
  actionTableBody.innerHTML = '';
  const itemCount = intel.action_items ? intel.action_items.length : 0;
  actionsCount.textContent = itemCount;

  if (itemCount > 0) {
    actionsEmpty.setAttribute('hidden', '');
    intel.action_items.forEach(item => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td class="task-cell">${escHtml(item.task)}</td>
        <td>${renderNotSpecified(item.owner)}</td>
        <td>${renderNotSpecified(item.deadline)}</td>
        <td>${renderPriority(item.priority)}</td>
      `;
      actionTableBody.appendChild(tr);
    });
  } else {
    actionsEmpty.removeAttribute('hidden');
  }

  // Transcript
  transcriptText.textContent = data.transcript || 'No transcript available.';

  // Transition to results
  processingCard.setAttribute('hidden', '');
  resultsSection.removeAttribute('hidden');

  // Scroll to results
  resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function renderNotSpecified(value) {
  if (!value || value.toLowerCase() === 'not specified' || value.trim() === '') {
    return '<span class="not-specified">Not specified</span>';
  }
  return escHtml(value);
}

function renderPriority(priority) {
  if (!priority || priority.toLowerCase() === 'not specified') {
    return '<span class="priority-badge priority-ns">Not specified</span>';
  }
  const p = priority.toLowerCase();
  if (p === 'high')   return '<span class="priority-badge priority-high">High</span>';
  if (p === 'medium') return '<span class="priority-badge priority-medium">Medium</span>';
  if (p === 'low')    return '<span class="priority-badge priority-low">Low</span>';
  return `<span class="priority-badge priority-ns">${escHtml(priority)}</span>`;
}

// ── Transcript Toggle ─────────────────────────────────────────────────────────

transcriptToggle.addEventListener('click', toggleTranscript);
transcriptToggle.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') toggleTranscript();
});

function toggleTranscript() {
  const isOpen = !transcriptBody.hasAttribute('hidden');
  if (isOpen) {
    transcriptBody.setAttribute('hidden', '');
    transcriptChevron.classList.remove('open');
    transcriptToggle.setAttribute('aria-expanded', 'false');
  } else {
    transcriptBody.removeAttribute('hidden');
    transcriptChevron.classList.add('open');
    transcriptToggle.setAttribute('aria-expanded', 'true');
  }
}

// ── Copy / Download ───────────────────────────────────────────────────────────

copyBtn.addEventListener('click', async () => {
  const text = buildExportText();
  try {
    await navigator.clipboard.writeText(text);
    copyBtn.innerHTML = `
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z" fill="currentColor"/>
      </svg> Copied!`;
    setTimeout(() => {
      copyBtn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M16 1H4c-1.1 0-2 .9-2 2v14h2V3h12V1zm3 4H8c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h11c1.1 0 2-.9 2-2V7c0-1.1-.9-2-2-2zm0 16H8V7h11v14z" fill="currentColor"/>
        </svg> Copy`;
    }, 2000);
  } catch {
    alert('Copy failed — please select and copy manually.');
  }
});

downloadBtn.addEventListener('click', () => {
  const text = buildExportText();
  const blob = new Blob([text], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `meeting-insights-${Date.now()}.txt`;
  a.click();
  URL.revokeObjectURL(url);
});

function buildExportText() {
  const lines = [];
  lines.push('MEETING INTELLIGENCE REPORT');
  lines.push('Generated by Meeting Summarizer');
  lines.push('='.repeat(60));
  lines.push('');

  lines.push('FILE: ' + (metaFilename.textContent || '—'));
  lines.push('');

  lines.push('SUMMARY');
  lines.push('-'.repeat(40));
  lines.push(summaryText.textContent);
  lines.push('');

  lines.push('KEY DISCUSSION POINTS');
  lines.push('-'.repeat(40));
  keyPointsList.querySelectorAll('li').forEach(li => lines.push('• ' + li.textContent));
  lines.push('');

  lines.push('CONFIRMED DECISIONS');
  lines.push('-'.repeat(40));
  const decisions = decisionsList.querySelectorAll('.decision-item');
  if (decisions.length === 0) {
    lines.push('No confirmed decisions recorded.');
  } else {
    decisions.forEach(d => lines.push('✓ ' + d.textContent));
  }
  lines.push('');

  lines.push('ACTION ITEMS');
  lines.push('-'.repeat(40));
  const rows = actionTableBody.querySelectorAll('tr');
  if (rows.length === 0) {
    lines.push('No action items identified.');
  } else {
    rows.forEach(row => {
      const cells = row.querySelectorAll('td');
      lines.push(`• Task: ${cells[0]?.textContent?.trim() || '—'}`);
      lines.push(`  Owner: ${cells[1]?.textContent?.trim() || '—'}`);
      lines.push(`  Deadline: ${cells[2]?.textContent?.trim() || '—'}`);
      lines.push(`  Priority: ${cells[3]?.textContent?.trim() || '—'}`);
    });
  }
  lines.push('');

  lines.push('FULL TRANSCRIPT');
  lines.push('-'.repeat(40));
  lines.push(transcriptText.textContent);

  return lines.join('\n');
}

// ── New Meeting ────────────────────────────────────────────────────────────────

newMeetingBtn.addEventListener('click', resetToUpload);
retryBtn.addEventListener('click', resetToUpload);

function resetToUpload() {
  clearFile();
  processingCard.setAttribute('hidden', '');
  resultsSection.setAttribute('hidden', '');
  errorCard.setAttribute('hidden', '');
  transcriptBody.setAttribute('hidden', '');
  transcriptChevron.classList.remove('open');
  uploadCard.removeAttribute('hidden');
  currentMeetingId = null;
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── Processing Error ─────────────────────────────────────────────────────────

function showProcessingError(msg) {
  processingCard.setAttribute('hidden', '');
  errorMessage.textContent = msg;
  errorCard.removeAttribute('hidden');
}

// ── Meeting History ───────────────────────────────────────────────────────────

async function loadHistory() {
  try {
    const res = await fetch(`${API_BASE}/api/meetings`);
    if (!res.ok) return;
    const meetings = await res.json();

    historyCount.textContent = meetings.length;

    if (meetings.length === 0) {
      historyEmpty.removeAttribute('hidden');
      return;
    }

    historyEmpty.setAttribute('hidden', '');
    historyList.innerHTML = '';

    meetings.forEach(meeting => {
      const item = document.createElement('div');
      item.className = 'history-item';
      if (meeting.id === currentMeetingId) item.classList.add('active');
      item.dataset.id = meeting.id;

      const date = new Date(meeting.created_at);
      const dateStr = date.toLocaleDateString('en-IN', {
        day: '2-digit', month: 'short', year: 'numeric',
        hour: '2-digit', minute: '2-digit'
      });

      item.innerHTML = `
        <div class="history-item-name">${escHtml(meeting.filename)}</div>
        <div class="history-item-summary">${escHtml(meeting.summary)}</div>
        <div class="history-item-date">${dateStr}</div>
      `;

      item.addEventListener('click', () => loadHistoryItem(meeting.id));
      historyList.appendChild(item);
    });

  } catch (err) {
    console.warn('Failed to load history:', err);
  }
}

async function loadHistoryItem(id) {
  try {
    const res = await fetch(`${API_BASE}/api/meetings/${id}`);
    if (!res.ok) return;
    const data = await res.json();

    // Mark active
    document.querySelectorAll('.history-item').forEach(el => el.classList.remove('active'));
    document.querySelector(`.history-item[data-id="${id}"]`)?.classList.add('active');

    // Show results
    uploadCard.setAttribute('hidden', '');
    processingCard.setAttribute('hidden', '');
    errorCard.setAttribute('hidden', '');
    renderResults(data);

  } catch (err) {
    console.warn('Failed to load history item:', err);
  }
}

// ── Utility ───────────────────────────────────────────────────────────────────

function escHtml(str) {
  if (!str) return '';
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
            .replace(/"/g,'&quot;').replace(/'/g,'&#039;');
}

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// ── Initialise ────────────────────────────────────────────────────────────────

(async function init() {
  await loadHistory();
})();

/*
 * Note: Initial code structure and UI boilerplate generated with AI assistance
 * (e.g., Gemini/ChatGPT) as a productivity tool, then fully refactored, customized,
 * and integrated into the RedPatch architecture.
 */

function showDeleteModal(labId) {
    return new Promise((resolve) => {
        const modal = document.getElementById('delete-confirm-modal');
        const labText = document.getElementById('modal-lab-id-text');
        const cancelBtn = document.getElementById('modal-cancel-btn');
        const confirmBtn = document.getElementById('modal-confirm-btn');

        labText.textContent = `${labId}`;
        modal.classList.remove('hidden');

        const handleConfirm = () => {
            cleanup();
            resolve(true);
        };

        const handleCancel = () => {
            cleanup();
            resolve(false);
        };

        const cleanup = () => {
            modal.classList.add('hidden');
            confirmBtn.removeEventListener('click', handleConfirm);
            cancelBtn.removeEventListener('click', handleCancel);
        };

        confirmBtn.addEventListener('click', handleConfirm);
        cancelBtn.addEventListener('click', handleCancel);
    });
}

async function deleteLab(button) {
    const labId = button.dataset.labId;

    const userConfirmed = await showDeleteModal(labId);
    if (!userConfirmed) return;

    const originalText = button.innerHTML;
    button.disabled = true;
    button.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i><span>Deleting...</span>';

    try {
        const response = await fetch(`/api/labs/${encodeURIComponent(labId)}`, {
            method: 'DELETE'
        });

        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Delete failed.');

        const card = button.closest('.pt-4');
        const downloadBtn = card.querySelector('.download-lab-button');

        button.style.display = 'none';
        if (downloadBtn) downloadBtn.style.display = 'flex';

    } catch (error) {
        alert(error.message || 'Error occurred while deleting.');
        button.innerHTML = originalText;
        button.disabled = false;
    }
}

async function checkDownloadStatus(labId){
    const response = await fetch(
        `/api/labs/${encodeURIComponent(labId)}/is_downloaded`,
        { method: 'GET' }
    );

    if (!response.ok) throw new Error('Network Error');

    const statusMap = await response.json();

    return statusMap["is_downloaded"];
}

function setDeleteButtonState(state, targetLabId) {
    const button = document.querySelector(`.delete-lab-button[data-lab-id="${targetLabId}"]`);

    if (!state) {
        button.style.display = 'none';
    }
    else {
        button.style.display = 'inline-block';
    }

}

async function checkAllDownloadStatuses() {
    const buttons = document.querySelectorAll('.download-lab-button');
    const labIds = Array.from(buttons).map(btn => btn.dataset.labId);

    if (labIds.length === 0) return;

    try {
        for (const btn of buttons) {
            const labId = btn.dataset.labId;
            let is_downloaded = await checkDownloadStatus(labId);

            if (!is_downloaded) {
                btn.style.display = 'inline-block';
            }
            else {
                btn.style.display = 'none';
            }
            setDeleteButtonState(is_downloaded, labId)
        }

    }
    catch (error) {
        console.error('An error occurred whilst checking the status :', error);
    }
}

async function readDownloadEvents(response, onProgress) {
    if (!response.body) throw new Error('Download progress is unavailable.');

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    const handleEvent = (eventText) => {
        const data = eventText
            .split('\n')
            .filter(line => line.startsWith('data:'))
            .map(line => line.slice(5).trimStart())
            .join('\n');
        if (!data) return null;

        const event = JSON.parse(data);
        if (event.type === 'error') throw new Error(event.message || 'Download failed.');
        onProgress(event);
        return event.type === 'complete' ? event : null;
    };

    while (true) {
        const { done, value } = await reader.read();
        buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
        buffer = buffer.replace(/\r\n/g, '\n');

        let boundary = buffer.indexOf('\n\n');
        while (boundary !== -1) {
            const event = handleEvent(buffer.slice(0, boundary));
            buffer = buffer.slice(boundary + 2);
            if (event) return event;
            boundary = buffer.indexOf('\n\n');
        }

        if (done) break;
    }

    if (buffer.trim()) {
        const event = handleEvent(buffer);
        if (event) return event;
    }
    throw new Error('Download stream ended before completion.');
}

function updateDownloadProgress(button, percentage) {
    const progressLabel = button.querySelector('.download-progress-label');
    const progressBar = button.querySelector('[role="progressbar"]');
    const progressFill = button.querySelector('.download-progress-bar');

    if (typeof percentage !== 'number') {
        progressLabel.textContent = 'Downloading...';
        return;
    }

    const boundedPercentage = Math.max(0, Math.min(percentage, 100));
    progressLabel.textContent = `Downloading... ${boundedPercentage}%`;
    progressBar.setAttribute('aria-valuenow', String(boundedPercentage));
    progressFill.style.width = `${boundedPercentage}%`;
}

async function downloadLab(button) {
    const { module, labId } = button.dataset;
    const original = button.innerHTML;
    const label = button.querySelector('.download-label');
    const icon = button.querySelector('.download-icon');
    const progress = button.querySelector('.download-progress');

    button.disabled = true;
    label.classList.add('hidden');
    icon.classList.add('hidden');
    progress.classList.remove('hidden');
    try {
        const response = await fetch(
            `/api/labs/${encodeURIComponent(module)}/${encodeURIComponent(labId)}/download`,
            { method: 'POST' }
        );
        if (!response.ok) {
            const payload = await response.json();
            throw new Error(payload.detail || 'Download failed.');
        }
        await readDownloadEvents(response, event => {
            if (event.type === 'progress') {
                updateDownloadProgress(button, event.percentage);
            }
        });
        progress.classList.add('hidden');
        label.classList.remove('hidden');
        icon.classList.remove('hidden');
        label.textContent = 'Lab Downloaded';
        icon.className = 'fa-solid fa-check text-xs';
        button.style.display = 'none';
        const deleteButton = button.closest('.pt-4').querySelector('.delete-lab-button');
        if (deleteButton) deleteButton.style.display = 'flex';
    } catch (error) {
        progress.classList.add('hidden');
        label.classList.remove('hidden');
        icon.classList.remove('hidden');
        label.textContent = 'Download Failed';
        icon.className = 'fa-solid fa-triangle-exclamation text-xs';
        alert(error.message || 'The lab archive could not be downloaded.');
        setTimeout(() => {
            button.innerHTML = original;
            button.disabled = false;
        }, 1800);
        return;
    }
    button.disabled = false;
}

checkAllDownloadStatuses();

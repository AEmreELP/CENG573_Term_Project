const STATUS_LABELS = {
  pending: 'Pending',
  in_progress: 'In Progress',
  completed: 'Completed',
};

const STATUS_BADGES = {
  pending: 'text-bg-secondary',
  in_progress: 'text-bg-primary',
  completed: 'text-bg-success',
};

const taskForm = document.getElementById('task-form');
const formHeading = document.getElementById('task-form-heading');
const editingIdInput = document.getElementById('editing-task-id');
const titleInput = document.getElementById('title');
const descriptionInput = document.getElementById('description');
const submitBtn = document.getElementById('submit-btn');
const cancelEditBtn = document.getElementById('cancel-edit-btn');

const lookupForm = document.getElementById('lookup-form');
const lookupIdInput = document.getElementById('lookup-id');
const refreshBtn = document.getElementById('refresh-btn');

const statusBanner = document.getElementById('status-banner');
const responseMeta = document.getElementById('response-meta');
const jsonOutput = document.getElementById('json-output');
const tasksCountBadge = document.getElementById('tasks-count-badge');
const emptyState = document.getElementById('empty-state');
const tableContainer = document.getElementById('table-container');
const tasksTbody = document.getElementById('tasks-tbody');

function showBanner(message, isError = false) {
  statusBanner.textContent = message;
  statusBanner.className = `alert mb-3 ${isError ? 'alert-danger' : 'alert-success'}`;
}

function displayJsonResponse(method, path, status, data) {
  responseMeta.textContent = `${method} ${path} -> ${status}`;
  responseMeta.className = `badge ${status >= 200 && status < 300 ? 'text-bg-success' : 'text-bg-danger'}`;
  jsonOutput.textContent = JSON.stringify(data, null, 2);
}

function getSelectedStatus() {
  const checked = taskForm.querySelector('input[name="status"]:checked');
  return checked ? checked.value : 'pending';
}

function setSelectedStatus(statusValue) {
  const radio = taskForm.querySelector(`input[name="status"][value="${statusValue}"]`);
  if (radio) {
    radio.checked = true;
  }
}

function resetFormMode() {
  editingIdInput.value = '';
  taskForm.reset();
  setSelectedStatus('pending');
  formHeading.textContent = 'Create New Task';
  submitBtn.textContent = 'Create task (POST)';
  submitBtn.className = 'btn btn-primary flex-grow-1 btn-touch';
  cancelEditBtn.classList.add('d-none');
}

function enterEditMode(task) {
  editingIdInput.value = String(task.id);
  titleInput.value = task.title;
  descriptionInput.value = task.description || '';
  setSelectedStatus(task.status);
  formHeading.textContent = `Update Task #${task.id}`;
  submitBtn.textContent = `Save changes (PUT #${task.id})`;
  submitBtn.className = 'btn btn-warning flex-grow-1 btn-touch';
  cancelEditBtn.classList.remove('d-none');
  titleInput.focus();
}

function renderTasksTable(tasks) {
  tasksTbody.replaceChildren();
  const count = tasks.length;
  tasksCountBadge.textContent = `${count} task${count === 1 ? '' : 's'}`;

  if (count === 0) {
    emptyState.classList.remove('d-none');
    tableContainer.classList.add('d-none');
    return;
  }

  emptyState.classList.add('d-none');
  tableContainer.classList.remove('d-none');

  tasks.forEach((task) => {
    const tr = document.createElement('tr');

    const thTitle = document.createElement('th');
    thTitle.scope = 'row';
    thTitle.textContent = task.title;

    const tdId = document.createElement('td');
    tdId.textContent = String(task.id);

    const tdDesc = document.createElement('td');
    tdDesc.textContent = task.description || '—';

    const tdStatus = document.createElement('td');
    const badge = document.createElement('span');
    badge.className = `badge ${STATUS_BADGES[task.status] || 'text-bg-secondary'}`;
    badge.textContent = STATUS_LABELS[task.status] || task.status;
    tdStatus.appendChild(badge);

    const tdCreated = document.createElement('td');
    tdCreated.textContent = task.created_at;

    const tdActions = document.createElement('td');
    const actionGroup = document.createElement('div');
    actionGroup.className = 'd-flex flex-wrap gap-1';

    const viewBtn = document.createElement('button');
    viewBtn.type = 'button';
    viewBtn.className = 'btn btn-outline-primary btn-sm';
    viewBtn.textContent = 'GET JSON';
    viewBtn.addEventListener('click', () => fetchTaskById(task.id));

    const editBtn = document.createElement('button');
    editBtn.type = 'button';
    editBtn.className = 'btn btn-outline-secondary btn-sm';
    editBtn.textContent = 'Edit';
    editBtn.addEventListener('click', () => enterEditMode(task));

    const deleteBtn = document.createElement('button');
    deleteBtn.type = 'button';
    deleteBtn.className = 'btn btn-outline-danger btn-sm';
    deleteBtn.textContent = 'Delete';
    deleteBtn.addEventListener('click', () => deleteTaskById(task.id));

    actionGroup.append(viewBtn, editBtn, deleteBtn);
    tdActions.appendChild(actionGroup);

    tr.append(thTitle, tdId, tdDesc, tdStatus, tdCreated, tdActions);
    tasksTbody.appendChild(tr);
  });
}

async function loadAllTasks(updateInspector = false) {
  const path = '/api/tasks';
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  if (updateInspector) {
    displayJsonResponse('GET', path, response.status, data);
  }
  if (response.ok && Array.isArray(data.tasks)) {
    renderTasksTable(data.tasks);
  }
}

async function fetchTaskById(taskId) {
  const path = `/api/tasks/${encodeURIComponent(taskId)}`;
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  displayJsonResponse('GET', path, response.status, data);
  if (response.ok) {
    showBanner(`Retrieved task #${taskId} in JSON format.`);
  } else {
    showBanner(data.error || 'Could not retrieve task.', true);
  }
}

async function deleteTaskById(taskId) {
  const path = `/api/tasks/${encodeURIComponent(taskId)}`;
  const response = await fetch(path, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  });
  const data = await response.json();
  displayJsonResponse('DELETE', path, response.status, data);
  if (response.ok) {
    if (editingIdInput.value === String(taskId)) {
      resetFormMode();
    }
    showBanner(`Deleted task #${taskId}.`);
    await loadAllTasks(false);
  } else {
    showBanner(data.error || 'Failed to delete task.', true);
  }
}

taskForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  submitBtn.disabled = true;

  const editingId = editingIdInput.value.trim();
  const method = editingId ? 'PUT' : 'POST';
  const path = editingId ? `/api/tasks/${encodeURIComponent(editingId)}` : '/api/tasks';
  const payload = {
    title: titleInput.value.trim(),
    description: descriptionInput.value.trim(),
    status: getSelectedStatus(),
  };

  try {
    const response = await fetch(path, {
      method,
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    displayJsonResponse(method, path, response.status, data);

    if (response.ok) {
      showBanner(data.message || 'Saved successfully.');
      resetFormMode();
      await loadAllTasks(false);
    } else {
      const detailText = data.details ? Object.values(data.details).join(' ') : '';
      showBanner(`${data.error || 'Request failed.'} ${detailText}`.trim(), true);
    }
  } finally {
    submitBtn.disabled = false;
  }
});

cancelEditBtn.addEventListener('click', () => {
  resetFormMode();
});

lookupForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const idVal = lookupIdInput.value.trim();
  if (idVal) {
    await fetchTaskById(idVal);
  }
});

refreshBtn.addEventListener('click', async () => {
  await loadAllTasks(true);
});

loadAllTasks(true);

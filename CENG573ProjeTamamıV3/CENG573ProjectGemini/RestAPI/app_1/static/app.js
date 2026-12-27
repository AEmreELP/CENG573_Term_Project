const userForm = document.getElementById('user-form');
const formHeading = document.getElementById('user-form-heading');
const editingIdInput = document.getElementById('editing-user-id');
const usernameInput = document.getElementById('username');
const emailInput = document.getElementById('email');
const fullNameInput = document.getElementById('full_name');
const submitBtn = document.getElementById('submit-btn');
const cancelEditBtn = document.getElementById('cancel-edit-btn');

const lookupForm = document.getElementById('lookup-form');
const lookupIdInput = document.getElementById('lookup-id');
const refreshBtn = document.getElementById('refresh-btn');

const statusBanner = document.getElementById('status-banner');
const responseMeta = document.getElementById('response-meta');
const jsonOutput = document.getElementById('json-output');
const usersCountBadge = document.getElementById('users-count-badge');
const emptyState = document.getElementById('empty-state');
const tableContainer = document.getElementById('table-container');
const usersTbody = document.getElementById('users-tbody');

function showBanner(message, isError = false) {
  statusBanner.textContent = message;
  statusBanner.className = `alert mb-3 ${isError ? 'alert-danger' : 'alert-success'}`;
}

function displayJsonResponse(method, path, status, data) {
  responseMeta.textContent = `${method} ${path} -> ${status}`;
  responseMeta.className = `badge ${status >= 200 && status < 300 ? 'text-bg-success' : 'text-bg-danger'}`;
  jsonOutput.textContent = JSON.stringify(data, null, 2);
}

function resetFormMode() {
  editingIdInput.value = '';
  userForm.reset();
  formHeading.textContent = 'Create New User';
  submitBtn.textContent = 'Create user (POST)';
  submitBtn.className = 'btn btn-primary flex-grow-1 btn-touch';
  cancelEditBtn.classList.add('d-none');
}

function enterEditMode(user) {
  editingIdInput.value = String(user.id);
  usernameInput.value = user.username;
  emailInput.value = user.email;
  fullNameInput.value = user.full_name || '';
  formHeading.textContent = `Update User #${user.id}`;
  submitBtn.textContent = `Save changes (PUT #${user.id})`;
  submitBtn.className = 'btn btn-warning flex-grow-1 btn-touch';
  cancelEditBtn.classList.remove('d-none');
  usernameInput.focus();
}

function renderUsersTable(users) {
  usersTbody.replaceChildren();
  const count = users.length;
  usersCountBadge.textContent = `${count} user${count === 1 ? '' : 's'}`;

  if (count === 0) {
    emptyState.classList.remove('d-none');
    tableContainer.classList.add('d-none');
    return;
  }

  emptyState.classList.add('d-none');
  tableContainer.classList.remove('d-none');

  users.forEach((user) => {
    const tr = document.createElement('tr');

    const thUsername = document.createElement('th');
    thUsername.scope = 'row';
    thUsername.textContent = user.username;

    const tdId = document.createElement('td');
    tdId.textContent = String(user.id);

    const tdName = document.createElement('td');
    tdName.textContent = user.full_name || '—';

    const tdEmail = document.createElement('td');
    tdEmail.textContent = user.email;

    const tdUpdated = document.createElement('td');
    tdUpdated.textContent = user.updated_at;

    const tdActions = document.createElement('td');
    const actionGroup = document.createElement('div');
    actionGroup.className = 'd-flex flex-wrap gap-1';

    const viewBtn = document.createElement('button');
    viewBtn.type = 'button';
    viewBtn.className = 'btn btn-outline-primary btn-sm';
    viewBtn.textContent = 'GET JSON';
    viewBtn.addEventListener('click', () => fetchUserById(user.id));

    const editBtn = document.createElement('button');
    editBtn.type = 'button';
    editBtn.className = 'btn btn-outline-secondary btn-sm';
    editBtn.textContent = 'Edit';
    editBtn.addEventListener('click', () => enterEditMode(user));

    const deleteBtn = document.createElement('button');
    deleteBtn.type = 'button';
    deleteBtn.className = 'btn btn-outline-danger btn-sm';
    deleteBtn.textContent = 'Delete';
    deleteBtn.addEventListener('click', () => deleteUserById(user.id));

    actionGroup.append(viewBtn, editBtn, deleteBtn);
    tdActions.appendChild(actionGroup);

    tr.append(thUsername, tdId, tdName, tdEmail, tdUpdated, tdActions);
    usersTbody.appendChild(tr);
  });
}

async function loadAllUsers(updateInspector = false) {
  const path = '/api/users';
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  if (updateInspector) {
    displayJsonResponse('GET', path, response.status, data);
  }
  if (response.ok && Array.isArray(data.users)) {
    renderUsersTable(data.users);
  }
}

async function fetchUserById(userId) {
  const path = `/api/users/${encodeURIComponent(userId)}`;
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  displayJsonResponse('GET', path, response.status, data);
  if (response.ok) {
    showBanner(`Retrieved user #${userId} in JSON format.`);
  } else {
    showBanner(data.error || 'Could not retrieve user.', true);
  }
}

async function deleteUserById(userId) {
  const path = `/api/users/${encodeURIComponent(userId)}`;
  const response = await fetch(path, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  });
  const data = await response.json();
  displayJsonResponse('DELETE', path, response.status, data);
  if (response.ok) {
    if (editingIdInput.value === String(userId)) {
      resetFormMode();
    }
    showBanner(`Deleted user #${userId}.`);
    await loadAllUsers(false);
  } else {
    showBanner(data.error || 'Failed to delete user.', true);
  }
}

userForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  submitBtn.disabled = true;

  const editingId = editingIdInput.value.trim();
  const method = editingId ? 'PUT' : 'POST';
  const path = editingId ? `/api/users/${encodeURIComponent(editingId)}` : '/api/users';
  const payload = {
    username: usernameInput.value.trim(),
    email: emailInput.value.trim(),
    full_name: fullNameInput.value.trim(),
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
      await loadAllUsers(false);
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
    await fetchUserById(idVal);
  }
});

refreshBtn.addEventListener('click', async () => {
  await loadAllUsers(true);
});

loadAllUsers(true);

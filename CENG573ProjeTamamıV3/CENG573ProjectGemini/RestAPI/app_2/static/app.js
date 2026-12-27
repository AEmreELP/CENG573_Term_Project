const productForm = document.getElementById('product-form');
const formHeading = document.getElementById('product-form-heading');
const editingIdInput = document.getElementById('editing-product-id');
const nameInput = document.getElementById('name');
const descriptionInput = document.getElementById('description');
const priceInput = document.getElementById('price');
const stockInput = document.getElementById('stock_quantity');
const submitBtn = document.getElementById('submit-btn');
const cancelEditBtn = document.getElementById('cancel-edit-btn');

const lookupForm = document.getElementById('lookup-form');
const lookupIdInput = document.getElementById('lookup-id');
const refreshBtn = document.getElementById('refresh-btn');

const statusBanner = document.getElementById('status-banner');
const responseMeta = document.getElementById('response-meta');
const jsonOutput = document.getElementById('json-output');
const productsCountBadge = document.getElementById('products-count-badge');
const emptyState = document.getElementById('empty-state');
const tableContainer = document.getElementById('table-container');
const productsTbody = document.getElementById('products-tbody');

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
  productForm.reset();
  formHeading.textContent = 'Add New Product';
  submitBtn.textContent = 'Add product (POST)';
  submitBtn.className = 'btn btn-primary flex-grow-1 btn-touch';
  cancelEditBtn.classList.add('d-none');
}

function enterEditMode(product) {
  editingIdInput.value = String(product.id);
  nameInput.value = product.name;
  descriptionInput.value = product.description || '';
  priceInput.value = Number(product.price).toFixed(2);
  stockInput.value = String(product.stock_quantity);
  formHeading.textContent = `Update Product #${product.id}`;
  submitBtn.textContent = `Save changes (PUT #${product.id})`;
  submitBtn.className = 'btn btn-warning flex-grow-1 btn-touch';
  cancelEditBtn.classList.remove('d-none');
  nameInput.focus();
}

function renderProductsTable(products) {
  productsTbody.replaceChildren();
  const count = products.length;
  productsCountBadge.textContent = `${count} product${count === 1 ? '' : 's'}`;

  if (count === 0) {
    emptyState.classList.remove('d-none');
    tableContainer.classList.add('d-none');
    return;
  }

  emptyState.classList.add('d-none');
  tableContainer.classList.remove('d-none');

  products.forEach((product) => {
    const tr = document.createElement('tr');

    const thName = document.createElement('th');
    thName.scope = 'row';
    thName.textContent = product.name;

    const tdId = document.createElement('td');
    tdId.textContent = String(product.id);

    const tdDesc = document.createElement('td');
    tdDesc.textContent = product.description || '—';

    const tdPrice = document.createElement('td');
    tdPrice.textContent = `$${Number(product.price).toFixed(2)}`;

    const tdStock = document.createElement('td');
    tdStock.textContent = String(product.stock_quantity);

    const tdActions = document.createElement('td');
    const actionGroup = document.createElement('div');
    actionGroup.className = 'd-flex flex-wrap gap-1';

    const viewBtn = document.createElement('button');
    viewBtn.type = 'button';
    viewBtn.className = 'btn btn-outline-primary btn-sm';
    viewBtn.textContent = 'GET JSON';
    viewBtn.addEventListener('click', () => fetchProductById(product.id));

    const editBtn = document.createElement('button');
    editBtn.type = 'button';
    editBtn.className = 'btn btn-outline-secondary btn-sm';
    editBtn.textContent = 'Edit';
    editBtn.addEventListener('click', () => enterEditMode(product));

    const deleteBtn = document.createElement('button');
    deleteBtn.type = 'button';
    deleteBtn.className = 'btn btn-outline-danger btn-sm';
    deleteBtn.textContent = 'Delete';
    deleteBtn.addEventListener('click', () => deleteProductById(product.id));

    actionGroup.append(viewBtn, editBtn, deleteBtn);
    tdActions.appendChild(actionGroup);

    tr.append(thName, tdId, tdDesc, tdPrice, tdStock, tdActions);
    productsTbody.appendChild(tr);
  });
}

async function loadAllProducts(updateInspector = false) {
  const path = '/api/products';
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  if (updateInspector) {
    displayJsonResponse('GET', path, response.status, data);
  }
  if (response.ok && Array.isArray(data.products)) {
    renderProductsTable(data.products);
  }
}

async function fetchProductById(productId) {
  const path = `/api/products/${encodeURIComponent(productId)}`;
  const response = await fetch(path, { headers: { Accept: 'application/json' } });
  const data = await response.json();
  displayJsonResponse('GET', path, response.status, data);
  if (response.ok) {
    showBanner(`Retrieved product #${productId} in JSON format.`);
  } else {
    showBanner(data.error || 'Could not retrieve product.', true);
  }
}

async function deleteProductById(productId) {
  const path = `/api/products/${encodeURIComponent(productId)}`;
  const response = await fetch(path, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  });
  const data = await response.json();
  displayJsonResponse('DELETE', path, response.status, data);
  if (response.ok) {
    if (editingIdInput.value === String(productId)) {
      resetFormMode();
    }
    showBanner(`Deleted product #${productId}.`);
    await loadAllProducts(false);
  } else {
    showBanner(data.error || 'Failed to delete product.', true);
  }
}

productForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  submitBtn.disabled = true;

  const editingId = editingIdInput.value.trim();
  const method = editingId ? 'PUT' : 'POST';
  const path = editingId ? `/api/products/${encodeURIComponent(editingId)}` : '/api/products';
  const payload = {
    name: nameInput.value.trim(),
    description: descriptionInput.value.trim(),
    price: Number(priceInput.value.trim()),
    stock_quantity: Number.parseInt(stockInput.value.trim(), 10),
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
      await loadAllProducts(false);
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
    await fetchProductById(idVal);
  }
});

refreshBtn.addEventListener('click', async () => {
  await loadAllProducts(true);
});

loadAllProducts(true);

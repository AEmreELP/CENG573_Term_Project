document.querySelectorAll('[data-toggle-password]').forEach((toggleButton) => {
  toggleButton.addEventListener('click', () => {
    const inputId = toggleButton.getAttribute('data-toggle-password');
    const passwordInput = document.getElementById(inputId);
    if (!passwordInput) return;

    const isVisible = passwordInput.type === 'text';
    passwordInput.type = isVisible ? 'password' : 'text';
    toggleButton.setAttribute('aria-pressed', String(!isVisible));
    toggleButton.setAttribute('aria-label', isVisible ? 'Show password' : 'Hide password');
    toggleButton.textContent = isVisible ? 'Show' : 'Hide';
  });
});

const firstInvalid = document.querySelector('[aria-invalid="true"]');
if (firstInvalid) {
  firstInvalid.focus();
}

document.querySelectorAll('form').forEach((form) => {
  form.addEventListener('submit', () => {
    if (form.checkValidity()) {
      const submitButton = form.querySelector('button[type="submit"]');
      if (submitButton) {
        submitButton.disabled = true;
      }
    }
  });
});

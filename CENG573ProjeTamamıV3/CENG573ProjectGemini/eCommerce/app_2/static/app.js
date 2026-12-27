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

document.addEventListener('DOMContentLoaded', function() {
  const toggle = document.getElementById('toggle-pass');
  const password = document.getElementById('password');

  if (toggle && password) {
    toggle.addEventListener('click', function() {
      const isPassword = password.type === 'password';
      password.type = isPassword ? 'text' : 'password';
      toggle.setAttribute('aria-pressed', isPassword ? 'true' : 'false');
    });
  }
});

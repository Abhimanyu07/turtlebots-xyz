document.getElementById('pair-robot').addEventListener('click', async (event) => {
  const status = document.getElementById('pairing-status');
  const field = document.getElementById('pairing-code');
  event.target.disabled = true;
  field.hidden = true;
  try {
    const response = await fetch('/pairing-code', {
      method: 'POST', headers: {'x-fleet-control': '1'},
    });
    if (!response.ok) throw new Error('Could not generate a pairing code. Reload and sign in again.');
    const result = await response.json();
    field.value = result.code;
    field.hidden = false;
    field.focus();
    field.select();
    status.textContent = 'Copy this code into the robot installer when prompted. It expires in 15 minutes and pairs one robot.';
  } catch (error) {
    status.textContent = error.message;
  } finally {
    event.target.disabled = false;
  }
});

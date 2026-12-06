const form = document.querySelector('#aptitude-attempt');
const timer = document.querySelector('#aptitude-timer');
const countdown = document.querySelector('#aptitude-countdown');
const feedback = document.querySelector('#aptitude-save-status');
const endsAt = Date.now() + Number(timer.dataset.remaining);
let pending = Promise.resolve();
let interval;

function updateCountdown() {
    const seconds = Math.max(0, Math.ceil((endsAt - Date.now()) / 1000));
    countdown.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
    if (!seconds) {
        clearInterval(interval);
        form.querySelectorAll('input[type="radio"], button').forEach((element) => {
            element.disabled = true;
        });
        window.setTimeout(() => window.location.reload(), 750);
    }
}

form.addEventListener('change', (event) => {
    if (event.target.type !== 'radio') return;
    const data = new FormData();
    data.append('csrfmiddlewaretoken', form.elements.csrfmiddlewaretoken.value);
    data.append('action', 'save');
    data.append('question', event.target.name);
    data.append('choice', event.target.value);
    feedback.textContent = 'Saving answer…';
    pending = pending.then(async () => {
        const response = await fetch(window.location.href, {
            method: 'POST', body: data, credentials: 'same-origin',
            headers: {Accept: 'application/json'},
        });
        if (!response.ok || !(await response.json()).saved) throw new Error('Save failed');
        feedback.textContent = 'Answer saved.';
    }).catch(() => {
        feedback.textContent = 'An answer did not autosave. Submit your attempt before time runs out.';
    });
});

interval = window.setInterval(updateCountdown, 250);
updateCountdown();

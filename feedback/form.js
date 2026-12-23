/* =============================================
   PhysioLens Feedback Form – Client-side logic
   ============================================= */

(function () {
  'use strict';

  const API_URL = '/api/feedback'; // proxied to Node backend on port 3000

  /* ── Element refs ── */
  const form        = document.getElementById('feedbackForm');
  const formCard    = document.getElementById('formCard');
  const successCard = document.getElementById('successCard');
  const submitBtn   = document.getElementById('submitBtn');
  const btnText     = submitBtn.querySelector('.btn-text');
  const btnLoader   = submitBtn.querySelector('.btn-loader');
  const resetBtn    = document.getElementById('resetBtn');

  const starGroup   = document.getElementById('starGroup');
  const stars       = Array.from(starGroup.querySelectorAll('.star'));
  const ratingInput = document.getElementById('rating');

  const commentsTA  = document.getElementById('comments');
  const charCount   = document.getElementById('charCount');

  const recommendCB = document.getElementById('wouldRecommend');
  const toggleText  = document.getElementById('toggleText');

  /* ── Star rating ── */
  function setStars(value) {
    stars.forEach(s => s.classList.toggle('active', +s.dataset.value <= value));
    ratingInput.value = value;
  }

  stars.forEach(star => {
    star.addEventListener('mouseenter', () => {
      stars.forEach(s => s.classList.toggle('active', +s.dataset.value <= +star.dataset.value));
    });
    star.addEventListener('mouseleave', () => {
      const cur = +ratingInput.value || 0;
      stars.forEach(s => s.classList.toggle('active', +s.dataset.value <= cur));
    });
    star.addEventListener('click', () => setStars(+star.dataset.value));
    star.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') setStars(+star.dataset.value);
    });
  });

  /* ── Character counter ── */
  commentsTA.addEventListener('input', () => {
    charCount.textContent = commentsTA.value.length;
  });

  /* ── Recommend toggle ── */
  recommendCB.addEventListener('change', () => {
    toggleText.textContent = recommendCB.checked ? 'Yes' : 'No';
  });

  /* ── Validation helpers ── */
  function showError(fieldId, msg) {
    const el = document.getElementById('err-' + fieldId);
    if (el) el.textContent = msg;
    const input = document.getElementById(fieldId);
    if (input) input.classList.add('invalid');
  }

  function clearError(fieldId) {
    const el = document.getElementById('err-' + fieldId);
    if (el) el.textContent = '';
    const input = document.getElementById(fieldId);
    if (input) input.classList.remove('invalid');
  }

  function validateForm() {
    let ok = true;

    const name = document.getElementById('fullName').value.trim();
    clearError('fullName');
    if (!name) { showError('fullName', 'Full name is required.'); ok = false; }
    else if (name.length < 2) { showError('fullName', 'Name must be at least 2 characters.'); ok = false; }

    const email = document.getElementById('email').value.trim();
    clearError('email');
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      showError('email', 'Please enter a valid email address.'); ok = false;
    }

    clearError('rating');
    if (!ratingInput.value) { showError('rating', 'Please select a rating.'); ok = false; }

    const cat = document.getElementById('category').value;
    clearError('category');
    if (!cat) { showError('category', 'Please select a category.'); ok = false; }

    return ok;
  }

  /* Clear errors on input */
  ['fullName', 'email', 'category'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('input', () => clearError(id));
  });

  /* ── Submit ── */
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!validateForm()) return;

    const payload = {
      fullName:       document.getElementById('fullName').value.trim(),
      email:          document.getElementById('email').value.trim() || null,
      rating:         parseInt(ratingInput.value, 10),
      category:       document.getElementById('category').value,
      comments:       commentsTA.value.trim() || null,
      wouldRecommend: recommendCB.checked
    };

    /* Loading state */
    submitBtn.disabled = true;
    btnText.hidden     = true;
    btnLoader.hidden   = false;

    try {
      const res = await fetch(API_URL, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify(payload)
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.message || 'Server error. Please try again.');
      }

      /* Success */
      formCard.hidden    = true;
      successCard.hidden = false;
      window.scrollTo({ top: 0, behavior: 'smooth' });

    } catch (err) {
      alert(err.message || 'Something went wrong. Please try again.');
    } finally {
      submitBtn.disabled = false;
      btnText.hidden     = false;
      btnLoader.hidden   = true;
    }
  });

  /* ── Reset ── */
  resetBtn.addEventListener('click', () => {
    form.reset();
    setStars(0);
    charCount.textContent = '0';
    toggleText.textContent = 'Yes';
    ['fullName', 'email', 'rating', 'category'].forEach(clearError);
    successCard.hidden = true;
    formCard.hidden    = false;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

})();

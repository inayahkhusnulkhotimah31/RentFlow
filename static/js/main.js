/**
 * RentFlow - Main JavaScript
 * Handles animations, interactions, and UI behavior
 */
'use strict';

// ============================================================
// NAVBAR SCROLL EFFECT
// ============================================================
(function() {
  const navbar = document.querySelector('.rentflow-navbar');
  if (!navbar) return;
  const handler = () => navbar.classList.toggle('scrolled', window.scrollY > 40);
  window.addEventListener('scroll', handler, { passive: true });
  handler();
})();

// ============================================================
// SCROLL REVEAL (IntersectionObserver)
// ============================================================
(function() {
  const targets = document.querySelectorAll('.reveal, .reveal-left, .reveal-right');
  if (!targets.length) return;

  const observer = new IntersectionObserver((entries) => {
    entries.forEach(e => {
      if (e.isIntersecting) {
        e.target.classList.add('visible');
        observer.unobserve(e.target);
      }
    });
  }, { threshold: 0.12, rootMargin: '0px 0px -48px 0px' });

  targets.forEach(t => observer.observe(t));
})();

// ============================================================
// ANIMATED COUNTER
// ============================================================
function animateCounter(el) {
  const target  = parseFloat(el.dataset.target);
  const suffix  = el.dataset.suffix || '';
  const prefix  = el.dataset.prefix || '';
  const isFloat = el.dataset.float === 'true';
  const duration = 1800;
  const start = performance.now();

  function step(now) {
    const progress = Math.min((now - start) / duration, 1);
    const ease = 1 - Math.pow(1 - progress, 3);
    const val  = target * ease;
    el.textContent = prefix + (isFloat ? val.toFixed(1) : Math.round(val).toLocaleString('id-ID')) + suffix;
    if (progress < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

(function() {
  const counters = document.querySelectorAll('[data-counter]');
  if (!counters.length) return;

  const observer = new IntersectionObserver((entries) => {
    entries.forEach(e => {
      if (e.isIntersecting) {
        animateCounter(e.target);
        observer.unobserve(e.target);
      }
    });
  }, { threshold: 0.5 });

  counters.forEach(c => observer.observe(c));
})();

// ============================================================
// TOAST NOTIFICATIONS
// ============================================================
const Toast = {
  container: null,

  init() {
    if (this.container) return;
    this.container = document.createElement('div');
    this.container.className = 'toast-container-rf';
    document.body.appendChild(this.container);
  },

  show(title, message = '', type = 'info', duration = 4000) {
    this.init();
    const icons = {
      success: 'bi-check-circle-fill',
      error:   'bi-x-circle-fill',
      warning: 'bi-exclamation-triangle-fill',
      info:    'bi-info-circle-fill',
    };
    const toast = document.createElement('div');
    toast.className = `toast-rf ${type}`;
    toast.innerHTML = `
      <i class="bi ${icons[type] || icons.info} toast-icon"></i>
      <div class="flex-1">
        <div class="toast-title">${title}</div>
        ${message ? `<div class="toast-msg">${message}</div>` : ''}
      </div>
      <button class="toast-close" onclick="this.closest('.toast-rf').remove()">
        <i class="bi bi-x"></i>
      </button>
      ${duration > 0 ? `<div class="toast-rf-bar" style="animation-duration:${duration}ms;"></div>` : ''}
    `;
    this.container.appendChild(toast);
    if (duration > 0) {
      setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(10px)';
        toast.style.transition = 'opacity .3s, transform .3s';
        setTimeout(() => toast.remove(), 300);
      }, duration);
    }
    return toast;
  },

  success(title, msg)  { return this.show(title, msg, 'success'); },
  error(title, msg)    { return this.show(title, msg, 'error'); },
  warning(title, msg)  { return this.show(title, msg, 'warning'); },
  info(title, msg)     { return this.show(title, msg, 'info'); },
};
window.Toast = Toast;

// ============================================================
// FAQ ACCORDION
// ============================================================
(function() {
  document.querySelectorAll('.faq-question').forEach(btn => {
    btn.addEventListener('click', function() {
      const answer  = this.nextElementSibling;
      const isOpen  = this.classList.contains('open');
      // Close all
      document.querySelectorAll('.faq-question.open').forEach(q => {
        q.classList.remove('open');
        q.nextElementSibling.classList.remove('open');
      });
      if (!isOpen) {
        this.classList.add('open');
        answer.classList.add('open');
      }
    });
  });
})();

// ============================================================
// PASSWORD VISIBILITY TOGGLE
// ============================================================
(function() {
  document.querySelectorAll('.toggle-password').forEach(btn => {
    btn.addEventListener('click', function() {
      const input = document.querySelector(this.dataset.target);
      if (!input) return;
      const isText = input.type === 'text';
      input.type = isText ? 'password' : 'text';
      this.querySelector('i').className = isText ? 'bi bi-eye' : 'bi bi-eye-slash';
    });
  });
})();

// ============================================================
// SIDEBAR TOGGLE (Admin, Super Admin & Customer)
// ============================================================
(function() {
  const sidebar = document.getElementById('adminSidebar') || document.getElementById('customerSidebar');
  const overlay = document.getElementById('sidebarOverlay') || document.getElementById('customerSidebarOverlay');
  if (!sidebar) return;

  const isMobile = () => window.innerWidth < 992;

  const openMobile = () => {
    sidebar.classList.add('mobile-open');
    if (overlay) overlay.classList.remove('d-none');
    document.body.classList.add('sidebar-open');
  };

  const closeMobile = () => {
    sidebar.classList.remove('mobile-open');
    if (overlay) overlay.classList.add('d-none');
    document.body.classList.remove('sidebar-open');
  };

  document.addEventListener('click', (e) => {
    const toggleBtn = e.target.closest('#sidebarToggle, #customerSidebarToggle, [data-sidebar-toggle]');
    if (toggleBtn) {
      if (isMobile()) {
        if (sidebar.classList.contains('mobile-open')) closeMobile();
        else openMobile();
      } else if (sidebar.id === 'adminSidebar') {
        sidebar.classList.toggle('collapsed');
        document.querySelector('.admin-main')?.classList.toggle('sidebar-collapsed');
      }
      return;
    }
    if (e.target.closest('[data-sidebar-close]') || (overlay && e.target === overlay)) {
      closeMobile();
      return;
    }
    if (isMobile() && e.target.closest('.sidebar-item')) {
      closeMobile();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && sidebar.classList.contains('mobile-open')) {
      closeMobile();
    }
  });

  window.addEventListener('resize', () => {
    if (!isMobile() && sidebar.classList.contains('mobile-open')) {
      closeMobile();
    }
    if (isMobile() && sidebar.classList.contains('collapsed')) {
      sidebar.classList.remove('collapsed');
      document.querySelector('.admin-main')?.classList.remove('sidebar-collapsed');
    }
  });

  window.addEventListener('orientationchange', () => {
    setTimeout(() => {
      if (!isMobile() && sidebar.classList.contains('mobile-open')) {
        closeMobile();
      }
    }, 120);
  });
})();

// ============================================================
// BOOKING DATE CALCULATION
// ============================================================
(function() {
  const startInput  = document.getElementById('start_date');
  const endInput    = document.getElementById('end_date');
  const durationEl  = document.getElementById('booking_duration');
  const totalEl     = document.getElementById('booking_total');
  const pricePerDay = parseFloat(document.querySelector('[data-price-per-day]')?.dataset.pricePerDay || 0);

  function recalc() {
    if (!startInput || !endInput || !startInput.value || !endInput.value) return;
    const start = new Date(startInput.value);
    const end   = new Date(endInput.value);
    if (end < start) {
      endInput.setCustomValidity('Tanggal selesai harus setelah tanggal mulai');
      return;
    }
    endInput.setCustomValidity('');
    const days  = Math.ceil((end - start) / 86400000) + 1;
    const qty   = parseInt(document.getElementById('quantity')?.value || 1);
    const total = days * pricePerDay * qty;

    if (durationEl) durationEl.textContent = days + ' hari';
    if (totalEl)    totalEl.textContent = 'Rp ' + total.toLocaleString('id-ID');
  }

  // Set min date to today
  if (startInput) {
    const today = new Date().toISOString().split('T')[0];
    startInput.min = today;
    startInput.addEventListener('change', () => {
      endInput.min = startInput.value;
      recalc();
    });
  }
  if (endInput) endInput.addEventListener('change', recalc);
  document.getElementById('quantity')?.addEventListener('change', recalc);
})();

// ============================================================
// CUSTOM CONFIRMATION MODAL (replaces native confirm())
// ============================================================
(function() {
  let modalEl = null;
  let bsModal = null;
  let pendingAction = null;

  function ensureModal() {
    if (modalEl) return;
    modalEl = document.createElement('div');
    modalEl.className = 'modal fade';
    modalEl.id = 'rfConfirmModal';
    modalEl.tabIndex = -1;
    modalEl.setAttribute('aria-hidden', 'true');
    modalEl.innerHTML = `
      <div class="modal-dialog modal-dialog-centered modal-sm">
        <div class="modal-content" style="border-radius:20px;">
          <div class="modal-body text-center p-4">
            <div style="width:54px;height:54px;border-radius:50%;background:#FEECEB;color:#C43E35;display:flex;align-items:center;justify-content:center;font-size:1.45rem;margin:0 auto .9rem;">
              <i class="bi bi-exclamation-triangle-fill"></i>
            </div>
            <h5 style="font-weight:800;color:var(--navy);margin-bottom:.4rem;">Konfirmasi</h5>
            <p id="rfConfirmMsg" style="font-size:.88rem;color:var(--gray-500);margin-bottom:1.25rem;">Apakah Anda yakin?</p>
            <div class="d-flex gap-2 justify-content-center">
              <button type="button" class="btn-rf-secondary flex-fill justify-content-center" style="padding:.55rem 1rem;border-radius:999px;font-size:.85rem;" data-bs-dismiss="modal">Batal</button>
              <button type="button" id="rfConfirmOk" class="btn flex-fill" style="background:#C43E35;color:#fff;padding:.55rem 1rem;border-radius:999px;font-size:.85rem;font-weight:600;border:none;">Ya, Lanjutkan</button>
            </div>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modalEl);
    bsModal = typeof bootstrap !== 'undefined' ? new bootstrap.Modal(modalEl) : null;
    modalEl.querySelector('#rfConfirmOk').addEventListener('click', () => {
      const fn = pendingAction;
      pendingAction = null;
      if (bsModal) bsModal.hide();
      if (fn) fn();
    });
    modalEl.addEventListener('hidden.bs.modal', () => { pendingAction = null; });
  }

  function askConfirm(message, onConfirm) {
    ensureModal();
    if (!bsModal) {
      if (window.confirm(message)) onConfirm();
      return;
    }
    modalEl.querySelector('#rfConfirmMsg').textContent = message || 'Apakah Anda yakin?';
    pendingAction = onConfirm;
    bsModal.show();
  }

  // Intercept inline onsubmit="return confirm('...')" forms cleanly
  document.querySelectorAll('form[onsubmit*="confirm("]').forEach(form => {
    const raw = form.getAttribute('onsubmit') || '';
    const m = raw.match(/confirm\((['"])([\s\S]*?)\1\)/);
    const msg = m ? m[2] : 'Apakah Anda yakin?';
    form.removeAttribute('onsubmit');
    form.addEventListener('submit', function(e) {
      if (form.dataset.rfConfirmed === '1') {
        delete form.dataset.rfConfirmed;
        return;
      }
      e.preventDefault();
      e.stopPropagation();
      askConfirm(msg, () => {
        form.dataset.rfConfirmed = '1';
        form.requestSubmit ? form.requestSubmit() : form.submit();
      });
    });
  });

  // Intercept [data-confirm] elements
  document.querySelectorAll('[data-confirm]').forEach(el => {
    el.addEventListener('click', function(e) {
      if (el.dataset.rfConfirmed === '1') {
        delete el.dataset.rfConfirmed;
        return;
      }
      e.preventDefault();
      askConfirm(this.dataset.confirm || 'Apakah Anda yakin?', () => {
        el.dataset.rfConfirmed = '1';
        el.click();
      });
    });
  });

  window.rfConfirm = askConfirm;
})();

// ============================================================
// FORM LOADING STATE
// ============================================================
document.querySelectorAll('form[data-loading]').forEach(form => {
  form.addEventListener('submit', function() {
    const btn = this.querySelector('[type="submit"]');
    if (!btn) return;
    const original = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-rf me-2"></span> ${btn.dataset.loadingText || 'Memproses...'}`;
    // Restore if redirect/error (cleanup)
    setTimeout(() => { btn.disabled = false; btn.innerHTML = original; }, 10000);
  });
});

// ============================================================
// AUTO-DISMISS FLASH ALERTS
// ============================================================
(function() {
  const alerts = document.querySelectorAll('.alert-auto-dismiss');
  alerts.forEach(a => {
    setTimeout(() => {
      a.style.opacity = '0';
      a.style.transform = 'translateY(-8px)';
      a.style.transition = 'opacity .4s, transform .4s';
      setTimeout(() => a.remove(), 400);
    }, 4500);
  });
})();

// ============================================================
// IMAGE PREVIEW FOR FILE INPUTS
// ============================================================
document.querySelectorAll('input[type="file"][data-preview]').forEach(input => {
  input.addEventListener('change', function() {
    const preview = document.getElementById(this.dataset.preview);
    if (!preview || !this.files[0]) return;
    const reader = new FileReader();
    reader.onload = e => {
      preview.src = e.target.result;
      preview.classList.remove('d-none');
    };
    reader.readAsDataURL(this.files[0]);
  });
});

// ============================================================
// PRICE FORMATTER INPUTS
// ============================================================
document.querySelectorAll('input[data-format="currency"]').forEach(input => {
  input.addEventListener('input', function() {
    let v = this.value.replace(/\D/g, '');
    this.value = v ? parseInt(v).toLocaleString('id-ID') : '';
  });
});

// ============================================================
// PRODUCT IMAGE GALLERY (detail page)
// ============================================================
(function() {
  const mainImg  = document.getElementById('mainProductImage');
  const thumbs   = document.querySelectorAll('.thumb-img');
  if (!mainImg || !thumbs.length) return;

  thumbs.forEach(t => {
    t.addEventListener('click', function() {
      mainImg.style.opacity = '0';
      setTimeout(() => {
        mainImg.src = this.dataset.full || this.src;
        mainImg.style.opacity = '1';
      }, 150);
      thumbs.forEach(x => x.classList.remove('active'));
      this.classList.add('active');
    });
  });
  mainImg.style.transition = 'opacity .15s';
})();

// ============================================================
// CHART HELPERS (used in admin dashboard/reports)
// ============================================================
window.RentFlowCharts = {
  defaultColors: [
    '#1F9B96','#FDE06B','#D7F3F6','#F6B7C6',
    '#14233C','#FF7F6B','#2CAEA9','#94A3B8'
  ],

  createLine(canvasId, labels, datasets, options = {}) {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === 'undefined') return null;
    return new Chart(ctx, {
      type: 'line',
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 750, easing: 'easeOutQuart' },
        interaction: { mode: 'index', intersect: false },
        plugins: { legend: { display: datasets.length > 1 } },
        scales: {
          y: { beginAtZero: true, grid: { color: '#EEF4F7' }, border: { display: false } },
          x: { grid: { display: false }, border: { display: false } }
        },
        ...options
      }
    });
  },

  createBar(canvasId, labels, data, label = '', color = '#D7F3F6') {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === 'undefined') return null;
    const bgColors = data.map((_, i) => (i === data.length - 1 ? '#FDE06B' : '#D7F3F6'));
    const hoverColors = data.map((_, i) => (i === data.length - 1 ? '#F7D142' : '#B7E8EE'));
    return new Chart(ctx, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          label, data,
          backgroundColor: bgColors,
          hoverBackgroundColor: hoverColors,
          borderColor: 'transparent',
          borderWidth: 0,
          borderRadius: { topLeft: 8, topRight: 8, bottomLeft: 4, bottomRight: 4 },
          maxBarThickness: 34,
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        animation: { duration: 750, easing: 'easeOutQuart' },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: '#FFFFFF',
            titleColor: '#1F9B96',
            bodyColor: '#7B8A9E',
            borderColor: '#E3EDF2',
            borderWidth: 1,
            padding: 10,
            cornerRadius: 12,
            displayColors: false,
          }
        },
        scales: {
          y: { beginAtZero: true, grid: { color: '#EEF4F7' }, border: { display: false }, ticks: { color: '#8D9BAE' } },
          x: { grid: { display: false }, border: { display: false }, ticks: { color: '#64748B' } }
        }
      }
    });
  },

  createDoughnut(canvasId, labels, data) {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === 'undefined') return null;
    return new Chart(ctx, {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data,
          backgroundColor: this.defaultColors.slice(0, data.length),
          borderWidth: 0,
          hoverOffset: 8,
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        animation: { duration: 800, animateRotate: true, animateScale: true, easing: 'easeOutQuart' },
        plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 8, color: '#14233C' } } },
        cutout: '68%',
      }
    });
  }
};

// ============================================================
// MOBILE NAVBAR COLLAPSE ON LINK CLICK
// ============================================================
(function() {
  const navbarCollapse = document.querySelector('.navbar-collapse');
  if (!navbarCollapse) return;
  navbarCollapse.querySelectorAll('.nav-link:not(.dropdown-toggle)').forEach(link => {
    link.addEventListener('click', () => {
      const bsCollapse = bootstrap.Collapse.getInstance(navbarCollapse);
      if (bsCollapse) bsCollapse.hide();
    });
  });
})();

// ============================================================
// INIT SERVER-SIDE FLASH MESSAGES AS TOAST
// ============================================================
(function() {
  const flashEl = document.getElementById('server-flash');
  if (!flashEl) return;
  const type = flashEl.dataset.type || 'info';
  const msg  = flashEl.dataset.message || '';
  if (msg) {
    const titles = { success: 'Berhasil', error: 'Error', warning: 'Peringatan', info: 'Informasi' };
    Toast.show(titles[type] || 'Info', msg, type);
  }
})();

// ============================================================
// SMOOTH NAVIGATION PROGRESS BAR
// ============================================================
(function() {
  const bar = document.createElement('div');
  bar.id = 'rfProgressBar';
  document.body.appendChild(bar);

  let timer = null;
  const start = () => {
    clearTimeout(timer);
    bar.classList.add('active');
    bar.style.width = '28%';
    timer = setTimeout(() => { bar.style.width = '68%'; }, 180);
    setTimeout(() => {
      if (bar.classList.contains('active')) bar.style.width = '88%';
    }, 900);
  };
  const done = () => {
    clearTimeout(timer);
    bar.style.width = '100%';
    setTimeout(() => {
      bar.classList.remove('active');
      setTimeout(() => { bar.style.width = '0%'; }, 250);
    }, 180);
  };

  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const href = a.getAttribute('href') || '';
    if (
      href.startsWith('#') ||
      href.startsWith('javascript:') ||
      href.startsWith('mailto:') ||
      href.startsWith('tel:') ||
      a.target === '_blank' ||
      a.hasAttribute('download') ||
      a.hasAttribute('data-bs-toggle')
    ) return;
    if (a.origin !== window.location.origin) return;
    start();
  });

  document.addEventListener('submit', (e) => {
    if (e.defaultPrevented) return;
    start();
  });

  window.addEventListener('pageshow', done);
})();

// ============================================================
// SOFT BUTTON RIPPLE EFFECT
// ============================================================
(function() {
  const sel = '.btn-rf-primary, .btn-rf-secondary, .btn-rf-amber, .btn-rf-outline, .btn-book-now, .rf-promo-btn, .sidebar-upgrade-btn';
  document.addEventListener('pointerdown', (e) => {
    const btn = e.target.closest(sel);
    if (!btn || btn.disabled) return;
    const rect = btn.getBoundingClientRect();
    const ripple = document.createElement('span');
    ripple.className = 'rf-ripple';
    ripple.style.left = (e.clientX - rect.left) + 'px';
    ripple.style.top = (e.clientY - rect.top) + 'px';
    btn.appendChild(ripple);
    setTimeout(() => ripple.remove(), 580);
  });
})();

// ============================================================
// STAGGERED SMOOTH ENTRANCE FOR CARDS & TABLE ROWS
// ============================================================
(function() {
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduced) return;

  const targets = [
    ...document.querySelectorAll('.stat-widget, .rf-promo-card, .product-card, .category-card'),
    ...Array.from(document.querySelectorAll('.rf-table tbody tr')).slice(0, 12)
  ];
  if (!targets.length) return;

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      const el = entry.target;
      const delay = parseInt(el.dataset.rfDelay || '0', 10);
      setTimeout(() => el.classList.add('rf-in'), delay);
      observer.unobserve(el);
    });
  }, { threshold: 0.06, rootMargin: '0px 0px -20px 0px' });

  targets.forEach((el, idx) => {
    el.classList.add('rf-stagger');
    el.dataset.rfDelay = String(Math.min((idx % 6) * 55, 280));
    observer.observe(el);
  });
})();

// ============================================================
// SMOOTH IMAGE FADE-IN ON LOAD
// ============================================================
(function() {
  document.querySelectorAll('.product-card-img, .product-detail-img').forEach((img) => {
    if (img.complete && img.naturalWidth > 0) return;
    img.classList.add('rf-img-fade');
    const show = () => img.classList.add('rf-loaded');
    img.addEventListener('load', show, { once: true });
    img.addEventListener('error', show, { once: true });
  });
})();

// ============================================================
// PREVENT ACCIDENTAL SCROLL-WHEEL CHANGES ON NUMBER INPUTS
// ============================================================
(function() {
  document.addEventListener('wheel', () => {
    const el = document.activeElement;
    if (el && el.tagName === 'INPUT' && el.type === 'number') {
      el.blur();
    }
  }, { passive: true });
})();

// ============================================================
// UNIVERSAL PASSWORD SHOW/HIDE TOGGLE
// ============================================================
(function() {
  function initPasswordToggles(root = document) {
    root.querySelectorAll('input[type="password"]').forEach((input) => {
      if (input.dataset.rfPwReady === '1') return;
      input.dataset.rfPwReady = '1';

      const wrap = document.createElement('div');
      wrap.className = 'rf-password-wrap';
      input.parentNode.insertBefore(wrap, input);
      wrap.appendChild(input);

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'rf-password-toggle';
      btn.setAttribute('aria-label', 'Tampilkan password');
      btn.setAttribute('title', 'Tampilkan password');
      btn.innerHTML = '<i class="bi bi-eye"></i>';

      btn.addEventListener('click', () => {
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        btn.setAttribute('aria-label', show ? 'Sembunyikan password' : 'Tampilkan password');
        btn.setAttribute('title', show ? 'Sembunyikan password' : 'Tampilkan password');
        btn.innerHTML = show ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
      });

      wrap.appendChild(btn);
    });
  }

  initPasswordToggles();
  window.rfInitPasswordToggles = initPasswordToggles;
})();

// ============================================================
// FLOATING BACK-TO-TOP BUTTON
// ============================================================
(function() {
  const btn = document.createElement('button');
  btn.id = 'rfBackToTop';
  btn.type = 'button';
  btn.setAttribute('aria-label', 'Kembali ke atas');
  btn.innerHTML = '<i class="bi bi-arrow-up"></i>';
  document.body.appendChild(btn);

  const toggle = () => btn.classList.toggle('visible', window.scrollY > 360);
  window.addEventListener('scroll', toggle, { passive: true });
  toggle();

  btn.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
})();

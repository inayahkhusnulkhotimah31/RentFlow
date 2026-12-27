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
// CONFIRM DELETE DIALOGS
// ============================================================
document.querySelectorAll('[data-confirm]').forEach(el => {
  el.addEventListener('click', function(e) {
    if (!confirm(this.dataset.confirm || 'Apakah Anda yakin?')) {
      e.preventDefault();
    }
  });
});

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
    '#2563EB','#F59E0B','#10B981','#EF4444',
    '#8B5CF6','#EC4899','#06B6D4','#84CC16'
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
        plugins: { legend: { display: datasets.length > 1 } },
        scales: {
          y: { beginAtZero: true, grid: { color: 'rgba(0,0,0,.04)' } },
          x: { grid: { display: false } }
        },
        ...options
      }
    });
  },

  createBar(canvasId, labels, data, label = '', color = '#2563EB') {
    const ctx = document.getElementById(canvasId);
    if (!ctx || typeof Chart === 'undefined') return null;
    return new Chart(ctx, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          label, data,
          backgroundColor: color + '33',
          borderColor: color,
          borderWidth: 2,
          borderRadius: 6,
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, grid: { color: 'rgba(0,0,0,.04)' } },
          x: { grid: { display: false } }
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
        plugins: { legend: { position: 'bottom' } },
        cutout: '65%',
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

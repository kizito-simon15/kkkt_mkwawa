/**
 * Amani & Peace Schools — main.js
 * Extends Dewi behavior with robust guards, smooth scrolling,
 * gallery/grid init, scrollspy, mobile drawer, and form validation.
 *
 * Load vendor files (Bootstrap, AOS, GLightbox, Swiper, Isotope,
 * imagesLoaded, PureCounter) before this script.
 */
(() => {
  'use strict';

  /* =========================
   * Tiny utilities
   * =======================*/
  const $  = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));
  const on = (el, ev, fn, opts) => el && el.addEventListener(ev, fn, opts);

  const throttle = (fn, wait = 100) => {
    let t = 0;
    return function (...args) {
      const now = Date.now();
      if (now - t >= wait) {
        t = now; fn.apply(this, args);
      }
    };
  };

  const prefersReduced = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* =========================
   * Cached elements
   * =======================*/
  const body   = $('body');
  const header = $('#header');
  const preloader = $('#preloader');
  const scrollTopBtn = $('.scroll-top');
  const navLinks = $$('.navmenu a');
  const mobileToggleBtn = $('.mobile-nav-toggle');     // the button
  const mobileToggleIcon = mobileToggleBtn?.querySelector('i'); // the <i> inside
  const mobileDrawer = $('#mobileDrawer');

  /* =========================
   * Header: scrolled state
   * =======================*/
  const toggleScrolled = throttle(() => {
    if (!header) return;
    const stickyish =
      header.classList.contains('scroll-up-sticky') ||
      header.classList.contains('sticky-top') ||
      header.classList.contains('fixed-top');

    if (stickyish) {
      (window.scrollY > 100) ? body.classList.add('scrolled')
                             : body.classList.remove('scrolled');
    }
  }, 50);

  on(document, 'scroll', toggleScrolled);
  on(window, 'load', toggleScrolled);

  /* =========================
   * Mobile drawer controls
   * =======================*/
  const setDrawerState = (open) => {
    if (!mobileDrawer) return;
    body.classList.toggle('mobile-nav-active', open);
    mobileDrawer.classList.toggle('open', open);

    if (mobileToggleIcon) {
      mobileToggleIcon.classList.toggle('bi-list', !open);
      mobileToggleIcon.classList.toggle('bi-x', open);
    }
  };

  const toggleDrawer = () => setDrawerState(!mobileDrawer?.classList.contains('open'));
  on(mobileToggleBtn, 'click', (e) => { e.preventDefault(); toggleDrawer(); });

  // Close on any link click inside drawer
  mobileDrawer?.querySelectorAll('a').forEach(a => {
    on(a, 'click', () => setDrawerState(false));
  });

  // Close on ESC
  on(document, 'keydown', (e) => {
    if (e.key === 'Escape' && mobileDrawer?.classList.contains('open')) setDrawerState(false);
  });

  /* =========================
   * Preloader
   * =======================*/
  if (preloader) on(window, 'load', () => preloader.remove());

  /* =========================
   * Scroll top button
   * =======================*/
  const toggleScrollTop = throttle(() => {
    if (!scrollTopBtn) return;
    (window.scrollY > 100) ? scrollTopBtn.classList.add('active')
                           : scrollTopBtn.classList.remove('active');
  }, 50);
  on(window, 'load', toggleScrollTop);
  on(document, 'scroll', toggleScrollTop);
  on(scrollTopBtn, 'click', (e) => {
    e.preventDefault();
    window.scrollTo({ top: 0, behavior: prefersReduced() ? 'auto' : 'smooth' });
  });

  /* =========================
   * Smooth scroll (respects scroll-margin-top)
   * =======================*/
  const smoothScrollTo = (hash) => {
    const target = hash && document.querySelector(hash);
    if (!target) return;
    const smt = parseInt(getComputedStyle(target).scrollMarginTop || '0', 10) || 0;
    const top = Math.max(0, target.offsetTop - smt);
    window.scrollTo({ top, behavior: prefersReduced() ? 'auto' : 'smooth' });
  };

  // Handle direct hash on load
  on(window, 'load', () => {
    if (window.location.hash) setTimeout(() => smoothScrollTo(window.location.hash), 100);
  });

  // Intercept same-page anchor clicks sitewide
  $$('a[href^="#"]').forEach(a => {
    on(a, 'click', (e) => {
      const href = a.getAttribute('href');
      if (!href || href === '#') return;
      const isSamePage = a.pathname === location.pathname && a.host === location.host;
      if (!isSamePage) return;
      const target = document.querySelector(href);
      if (!target) return;
      e.preventDefault();
      smoothScrollTo(href);
      // Close drawer if open
      if (mobileDrawer?.classList.contains('open')) setDrawerState(false);
      // Update URL hash without jumping
      history.pushState(null, '', href);
    });
  });

  /* =========================
   * AOS (Animate On Scroll)
   * =======================*/
  const aosInit = () => {
    if (!window.AOS) return;
    window.AOS.init({
      duration: 600,
      easing: 'ease-in-out',
      once: true,
      mirror: false,
      disable: prefersReduced()
    });
  };
  on(window, 'load', aosInit);

  /* =========================
   * GLightbox
   * =======================*/
  if (window.GLightbox) window.GLightbox({ selector: '.glightbox' });

  /* =========================
   * PureCounter
   * =======================*/
  if (window.PureCounter) new window.PureCounter();

  /* =========================
   * Swiper sliders
   * =======================*/
  const initSwiper = () => {
    if (!window.Swiper) return;
    $$('.init-swiper').forEach((wrap) => {
      const cfgEl = $('.swiper-config', wrap);
      let config = {};
      try { config = cfgEl ? JSON.parse(cfgEl.textContent.trim()) : {}; } catch { config = {}; }
      // eslint-disable-next-line no-new
      new window.Swiper(wrap, config);
    });
  };
  on(window, 'load', initSwiper);

  /* =========================
   * Isotope grid + filters (Gallery/Portfolio)
   * =======================*/
  const initIsotope = () => {
    if (!window.Isotope || !window.imagesLoaded) return;

    $$('.isotope-layout').forEach((isoWrap) => {
      const layout = isoWrap.getAttribute('data-layout') || 'masonry';
      const filter = isoWrap.getAttribute('data-default-filter') || '*';
      const sort   = isoWrap.getAttribute('data-sort') || 'original-order';
      const container = $('.isotope-container', isoWrap);
      if (!container) return;

      let iso = null;
      window.imagesLoaded(container, () => {
        iso = new window.Isotope(container, {
          itemSelector: '.isotope-item',
          layoutMode: layout,
          filter,
          sortBy: sort
        });
      });

      $$('.isotope-filters li', isoWrap).forEach((btn) => {
        on(btn, 'click', () => {
          const current = $('.isotope-filters .filter-active', isoWrap);
          current && current.classList.remove('filter-active');
          btn.classList.add('filter-active');
          iso && iso.arrange({ filter: btn.getAttribute('data-filter') });
          aosInit(); // recalc positions for AOS
        });
      });
    });
  };
  on(window, 'load', initIsotope);

  /* =========================
   * Scrollspy (highlights nav as you scroll)
   * =======================*/
  const scrollSpy = throttle(() => {
    const pos = window.scrollY + 200;
    navLinks.forEach((lnk) => {
      const hash = lnk.hash;
      if (!hash) return;
      const sec = document.querySelector(hash);
      if (!sec) return;
      const inView = pos >= sec.offsetTop && pos <= (sec.offsetTop + sec.offsetHeight);
      if (inView) {
        $$('.navmenu a.active').forEach((a) => a.classList.remove('active'));
        lnk.classList.add('active');
      }
    });
  }, 100);
  on(window, 'load', scrollSpy);
  on(document, 'scroll', scrollSpy);
  on(window, 'resize', throttle(scrollSpy, 150));

  /* =========================
   * Footer dynamic year
   * =======================*/
  const yearEl = $('#year');
  if (yearEl) yearEl.textContent = new Date().getFullYear();

  /* =========================
   * Bootstrap client-side validation
   * =======================*/
  const attachValidation = () => {
    $$('.needs-validation, .php-email-form').forEach((form) => {
      on(form, 'submit', (event) => {
        if (!form.checkValidity()) {
          event.preventDefault();
          event.stopPropagation();
        }
        form.classList.add('was-validated');
      });
    });
  };
  on(window, 'load', attachValidation);
})();

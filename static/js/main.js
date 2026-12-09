// ============================================================
// SHIV SHANKAR DOOR — Main JavaScript
// ============================================================

document.addEventListener('DOMContentLoaded', () => {

    // --- Navigation Scroll Effect ---
    const nav = document.getElementById('mainNav');
    if (nav) {
        const onScroll = () => {
            nav.classList.toggle('scrolled', window.scrollY > 30);
        };
        window.addEventListener('scroll', onScroll, { passive: true });
        onScroll();
    }

    // --- Mobile Menu Toggle ---
    const hamburger = document.getElementById('navToggle');
    const mobileMenu = document.getElementById('mobileMenu');
    if (hamburger && mobileMenu) {
        hamburger.addEventListener('click', () => {
            mobileMenu.classList.toggle('open');
            hamburger.classList.toggle('open');
        });
    }

    // --- Reveal-on-scroll animations ---
    // Only elements BELOW the fold are hidden and animated in. Anything already
    // visible on load is left alone (no hide-then-fade flicker), and people who
    // prefer reduced motion get everything immediately.
    const reveals = document.querySelectorAll('.door-card, .category-card, .section__header, .philosophy-card, .material-card, .ai-how-card, .contact-detail');
    const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!reduceMotion && 'IntersectionObserver' in window) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry, i) => {
                if (entry.isIntersecting) {
                    setTimeout(() => entry.target.classList.add('revealed'), i * 60);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.1 });
        reveals.forEach(el => {
            if (el.getBoundingClientRect().top >= window.innerHeight) {
                el.classList.add('reveal');
                observer.observe(el);
            }
        });
    }

    // --- Auto-dismiss messages ---
    const messages = document.querySelectorAll('.message');
    messages.forEach(msg => {
        setTimeout(() => {
            msg.style.opacity = '0';
            msg.style.transform = 'translateX(20px)';
            setTimeout(() => msg.remove(), 400);
        }, 5000);
    });

    // --- File upload drag over ---
    const fileUpload = document.getElementById('fileUpload');
    if (fileUpload) {
        fileUpload.addEventListener('dragover', (e) => {
            e.preventDefault();
            fileUpload.style.borderColor = 'var(--gold)';
        });
        fileUpload.addEventListener('dragleave', () => {
            fileUpload.style.borderColor = '';
        });
        fileUpload.addEventListener('drop', (e) => {
            e.preventDefault();
            fileUpload.style.borderColor = '';
        });
    }

});

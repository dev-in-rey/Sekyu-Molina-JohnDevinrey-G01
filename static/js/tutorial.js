(function () {
    "use strict";

    var root = document.getElementById("skTourRoot");
    if (!root) return;

    var role = (root.getAttribute("data-role") || "RESIDENT").toUpperCase();
    var autoStart = root.getAttribute("data-auto-start") === "true";
    var completeUrl = root.getAttribute("data-complete-url") || "";
    var csrfInput = root.querySelector('input[name="csrfmiddlewaretoken"]');

    var spotlight = document.getElementById("skTourSpotlight");
    var popover = document.getElementById("skTourPopover");
    var stepPill = document.getElementById("skTourStepPill");
    var titleEl = document.getElementById("skTourTitle");
    var bodyEl = document.getElementById("skTourBody");
    var prevBtn = document.getElementById("skTourPrevBtn");
    var nextBtn = document.getElementById("skTourNextBtn");
    var skipBtn = document.getElementById("skTourSkipBtn");
    var replayBtn = document.getElementById("skReplayTourBtn");
    var dotButtons = Array.prototype.slice.call(root.querySelectorAll("[data-tour-dot]"));

    var STEPS_BY_ROLE = {
        RESIDENT: [
            {
                primarySelector: "#skTourNav",
                fallbackSelector: "#skTourNavShell",
                title: "Step 1: Navigate Your Resident Portal",
                body: "Use the top navigation bar anytime to open your Household Units, Registered Vehicles, Digital Visitor Passes, HOA Notices, and Personal Security Profile.",
            },
            {
                primarySelector: "#skTourResidentStanding",
                fallbackSelector: "#skTourResidentBanner",
                title: "Step 2: Check HOA Verification & Quick Actions",
                body: "Monitor your HOA approval standing here (BR-13). Once verified by an HOA Administrator, enroll your subdivision Block & Lot unit and issue QR or 4-digit PIN passes.",
            },
            {
                primarySelector: "#skTourResidentWorkspace",
                fallbackSelector: "#mainContent",
                title: "Step 3: Manage Households & Visitor Passes",
                body: "Add or edit your household units on the left and view your active 4-digit PIN and QR visitor passes on the right so guests and couriers clear the gate in seconds.",
            },
        ],
        GUARD: [
            {
                primarySelector: "#skTourNav",
                fallbackSelector: "#skTourNavShell",
                title: "Step 1: Switch Checkpoint Modules",
                body: "Use the guard navigation bar to jump between Kiosk Home, PIN / QR Pass Validation, Walk-In Visitor Logging, Resident Vehicle Plates, Gate Logs, and HOA Notices.",
            },
            {
                primarySelector: "#skTourGuardActions",
                fallbackSelector: "#skTourGuardBanner",
                title: "Step 2: Run Fast Gate Clearances",
                body: "Click Validate PIN / QR to verify guest passes by camera or numeric keypad in under 15 seconds, tap Log Walk-In for unannounced visitors, or inspect authorized resident plates.",
            },
            {
                primarySelector: "#skTourGuardDirectory",
                fallbackSelector: "#mainContent",
                title: "Step 3: Search HOA-Verified Homeowners",
                body: "Filter approved subdivision residents in real time by name, username, or contact number—unverified and inactive accounts are excluded automatically under RA 10173.",
            },
        ],
        ADMIN: [
            {
                primarySelector: "#skTourNav",
                fallbackSelector: "#skTourNavShell",
                title: "Step 1: Navigate HOA Governance Tools",
                body: "Move across the Administration Console, Subdivision Households standing manager, Vehicle Directory, Gate Audit Logs (CSV/PDF export & 24h PII redaction), and Community Notices.",
            },
            {
                primarySelector: "#skTourAdminKpis",
                fallbackSelector: "#skTourAdminBanner",
                title: "Step 2: Monitor Community Security KPIs",
                body: "Review total subdivision accounts, pending resident approvals awaiting verification, cleared homeowners, and active guard and admin staffing at a glance.",
            },
            {
                primarySelector: "#skTourAdminRoster",
                fallbackSelector: "#mainContent",
                title: "Step 3: Approve Residents & Assign Roles",
                body: "Use the search bar and role filter to find pending registrations, approve verified homeowners (BR-13), assign RESIDENT, GUARD, or ADMIN roles, or toggle account access.",
            },
        ],
    };

    var steps = STEPS_BY_ROLE[role] || STEPS_BY_ROLE.RESIDENT;
    var currentIndex = 0;
    var isActive = false;
    var hasPersisted = !autoStart;
    var repositionTimer = null;

    function isVisibleRect(el) {
        if (!el) return false;
        var rect = el.getBoundingClientRect();
        return rect.width > 8 && rect.height > 8;
    }

    function resolveTarget(step) {
        var primary = document.querySelector(step.primarySelector);
        if (isVisibleRect(primary)) return primary;
        var fallback = document.querySelector(step.fallbackSelector);
        if (isVisibleRect(fallback)) return fallback;
        return document.getElementById("mainContent") || document.body;
    }

    function clamp(val, min, max) {
        return Math.max(min, Math.min(max, val));
    }

    function positionOverlay() {
        if (!isActive || !spotlight || !popover) return;
        var step = steps[currentIndex];
        var target = resolveTarget(step);
        var rect = target.getBoundingClientRect();
        var pad = 8;
        var vw = window.innerWidth;
        var vh = window.innerHeight;

        var spotTop = clamp(rect.top - pad, 6, vh - 40);
        var spotLeft = clamp(rect.left - pad, 6, vw - 40);
        var spotRight = clamp(rect.right + pad, spotLeft + 32, vw - 6);
        var spotBottom = clamp(rect.bottom + pad, spotTop + 32, vh - 6);
        var spotW = spotRight - spotLeft;
        var spotH = spotBottom - spotTop;

        spotlight.style.top = spotTop + "px";
        spotlight.style.left = spotLeft + "px";
        spotlight.style.width = spotW + "px";
        spotlight.style.height = spotH + "px";

        var popW = popover.offsetWidth || Math.min(400, vw - 24);
        var popH = popover.offsetHeight || 220;
        var gap = 14;
        var margin = 12;

        var popTop;
        var spaceBelow = vh - spotBottom - margin;
        var spaceAbove = spotTop - margin;

        if (spaceBelow >= popH + gap) {
            popTop = spotBottom + gap;
        } else if (spaceAbove >= popH + gap) {
            popTop = spotTop - popH - gap;
        } else {
            // Large tall section: anchor comfortably near bottom edge of viewport
            popTop = Math.max(margin, vh - popH - margin);
        }

        var idealLeft = spotLeft + spotW / 2 - popW / 2;
        var popLeft = clamp(idealLeft, margin, vw - popW - margin);

        popover.style.top = Math.round(popTop) + "px";
        popover.style.left = Math.round(popLeft) + "px";
    }

    function renderStep(index) {
        currentIndex = clamp(index, 0, steps.length - 1);
        var step = steps[currentIndex];
        var stepNumber = currentIndex + 1;

        if (stepPill) {
            stepPill.textContent = "Step " + stepNumber + " of " + steps.length;
        }
        if (titleEl) {
            titleEl.textContent = step.title;
        }
        if (bodyEl) {
            bodyEl.textContent = step.body;
        }
        if (prevBtn) {
            prevBtn.hidden = currentIndex === 0;
        }
        if (nextBtn) {
            if (currentIndex === steps.length - 1) {
                nextBtn.textContent = "Finish Tour";
            } else {
                nextBtn.textContent = "Next (Step " + (stepNumber + 1) + ") \u2192";
            }
        }

        dotButtons.forEach(function (dot, idx) {
            var active = idx === currentIndex;
            dot.classList.toggle("is-active", active);
            dot.setAttribute("aria-current", active ? "step" : "false");
        });

        var target = resolveTarget(step);
        var targetRect = target.getBoundingClientRect();
        var needsScroll =
            targetRect.top < 76 || targetRect.bottom > window.innerHeight - 80;

        if (needsScroll && typeof target.scrollIntoView === "function") {
            var prefersReduced =
                window.matchMedia &&
                window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            target.scrollIntoView({
                behavior: prefersReduced ? "auto" : "smooth",
                block: "center",
            });
            window.clearTimeout(repositionTimer);
            positionOverlay();
            repositionTimer = window.setTimeout(positionOverlay, 340);
        } else {
            positionOverlay();
        }
    }

    function persistTutorialCompletion() {
        if (hasPersisted || !completeUrl) return;
        hasPersisted = true;
        root.setAttribute("data-auto-start", "false");

        var csrfToken = csrfInput ? csrfInput.value : "";
        if (!csrfToken || typeof window.fetch !== "function") return;

        window
            .fetch(completeUrl, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": csrfToken,
                    "X-Requested-With": "XMLHttpRequest",
                },
            })
            .catch(function () {});
    }

    function startTour(startIndex) {
        isActive = true;
        root.hidden = false;
        renderStep(typeof startIndex === "number" ? startIndex : 0);
        if (nextBtn) {
            nextBtn.focus({ preventScroll: true });
        }
    }

    function closeTour() {
        if (!isActive) return;
        isActive = false;
        root.hidden = true;
        window.clearTimeout(repositionTimer);
        persistTutorialCompletion();
        if (replayBtn) {
            replayBtn.focus({ preventScroll: true });
        }
    }

    if (nextBtn) {
        nextBtn.addEventListener("click", function () {
            if (currentIndex < steps.length - 1) {
                renderStep(currentIndex + 1);
            } else {
                closeTour();
            }
        });
    }

    if (prevBtn) {
        prevBtn.addEventListener("click", function () {
            if (currentIndex > 0) {
                renderStep(currentIndex - 1);
            }
        });
    }

    if (skipBtn) {
        skipBtn.addEventListener("click", closeTour);
    }

    dotButtons.forEach(function (dot) {
        dot.addEventListener("click", function () {
            var targetIdx = parseInt(dot.getAttribute("data-tour-dot"), 10);
            if (!isNaN(targetIdx)) {
                renderStep(targetIdx);
            }
        });
    });

    if (replayBtn) {
        replayBtn.addEventListener("click", function () {
            startTour(0);
        });
    }

    document.addEventListener("keydown", function (event) {
        if (!isActive) return;
        if (event.key === "Escape") {
            event.preventDefault();
            closeTour();
        } else if (event.key === "ArrowRight") {
            event.preventDefault();
            if (currentIndex < steps.length - 1) {
                renderStep(currentIndex + 1);
            }
        } else if (event.key === "ArrowLeft") {
            event.preventDefault();
            if (currentIndex > 0) {
                renderStep(currentIndex - 1);
            }
        }
    });

    var rafPending = false;
    function scheduleReposition() {
        if (!isActive || rafPending) return;
        rafPending = true;
        window.requestAnimationFrame(function () {
            rafPending = false;
            positionOverlay();
        });
    }

    window.addEventListener("resize", scheduleReposition, { passive: true });
    window.addEventListener("scroll", scheduleReposition, { passive: true });

    if (autoStart) {
        window.setTimeout(function () {
            startTour(0);
        }, 350);
    }
})();

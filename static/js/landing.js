(function () {
    "use strict";

    var prefersReducedMotion =
        window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (!prefersReducedMotion) {
        document.documentElement.classList.add("sk-js-ready");
    }

    /* 1. Close mobile navbar drawer when clicking any landing anchor link */
    var navCollapse = document.getElementById("navPortal");
    var navAnchors = Array.prototype.slice.call(document.querySelectorAll(".sk-landing-anchor"));
    navAnchors.forEach(function (link) {
        link.addEventListener("click", function () {
            if (navCollapse && navCollapse.classList.contains("show") && typeof bootstrap !== "undefined") {
                bootstrap.Collapse.getOrCreateInstance(navCollapse).hide();
            }
        });
    });

    /* 2. Top scroll progress hairline */
    var progressBar = document.getElementById("skScrollProgress");
    function updateScrollProgress() {
        if (!progressBar) return;
        var docHeight = document.documentElement.scrollHeight - window.innerHeight;
        var pct = docHeight > 0 ? Math.min(100, Math.max(0, (window.scrollY / docHeight) * 100)) : 0;
        progressBar.style.width = pct.toFixed(1) + "%";
    }
    window.addEventListener("scroll", updateScrollProgress, { passive: true });
    window.addEventListener("resize", updateScrollProgress, { passive: true });
    updateScrollProgress();

    /* 3. Accurate scroll-spy for ALL 7 slices (top navbar + floating desktop rail) */
    var sliceNodes = Array.prototype.slice.call(document.querySelectorAll("[data-sk-slice]"));
    var railDots = Array.prototype.slice.call(document.querySelectorAll(".sk-rail-dot"));

    function setActiveSlice(sliceId) {
        var targetHash = "#" + sliceId;
        navAnchors.forEach(function (link) {
            link.classList.toggle("active", link.getAttribute("href") === targetHash);
        });
        railDots.forEach(function (dot) {
            var isMatch = dot.getAttribute("href") === targetHash;
            dot.classList.toggle("is-active", isMatch);
            if (isMatch) {
                dot.setAttribute("aria-current", "location");
            } else {
                dot.removeAttribute("aria-current");
            }
        });
    }

    if (sliceNodes.length) {
        var spyTicking = false;
        function updateActiveSliceOnScroll() {
            spyTicking = false;
            var marker = window.scrollY + Math.min(window.innerHeight * 0.35, 280);
            var activeId = sliceNodes[0].id;
            for (var i = 0; i < sliceNodes.length; i++) {
                if (sliceNodes[i].offsetTop <= marker) {
                    activeId = sliceNodes[i].id;
                }
            }
            if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 24) {
                activeId = sliceNodes[sliceNodes.length - 1].id;
            }
            setActiveSlice(activeId);
        }

        window.addEventListener(
            "scroll",
            function () {
                if (!spyTicking) {
                    spyTicking = true;
                    window.requestAnimationFrame(updateActiveSliceOnScroll);
                }
            },
            { passive: true }
        );
        updateActiveSliceOnScroll();
    }

    /* 4. Smooth scroll-reveal observer (progressive enhancement) */
    var revealNodes = Array.prototype.slice.call(document.querySelectorAll(".sk-reveal"));
    if (!prefersReducedMotion && "IntersectionObserver" in window && revealNodes.length) {
        var revealObserver = new IntersectionObserver(
            function (entries, observer) {
                entries.forEach(function (entry) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { rootMargin: "0px 0px -8% 0px", threshold: 0.05 }
        );
        revealNodes.forEach(function (node) {
            revealObserver.observe(node);
        });
    } else {
        revealNodes.forEach(function (node) {
            node.classList.add("is-visible");
        });
    }

    /* 5. Slice 04 Interactive 4-Step Workflow Switcher */
    var stepButtons = Array.prototype.slice.call(document.querySelectorAll("[data-step-trigger]"));
    var stepPanels = Array.prototype.slice.call(document.querySelectorAll("[data-step-panel]"));

    function activateWorkflowStep(stepNum) {
        stepButtons.forEach(function (btn) {
            var isMatch = btn.getAttribute("data-step-trigger") === stepNum;
            btn.classList.toggle("is-active", isMatch);
            btn.setAttribute("aria-selected", isMatch ? "true" : "false");
        });
        stepPanels.forEach(function (panel) {
            var isMatch = panel.getAttribute("data-step-panel") === stepNum;
            panel.hidden = !isMatch;
        });
    }

    stepButtons.forEach(function (btn) {
        btn.addEventListener("click", function () {
            activateWorkflowStep(btn.getAttribute("data-step-trigger"));
        });
    });

    /* 6. Slice 04 Illustrative Mini 4-Digit Guard PIN Keypad Demo (100% client-side) */
    var pinDisplay = document.getElementById("skDemoPinDisplay");
    var pinVerdict = document.getElementById("skDemoPinVerdict");
    var demoPinValue = "8056";

    function renderDemoPin() {
        if (!pinDisplay) return;
        var padded = (demoPinValue + "----").slice(0, 4);
        pinDisplay.textContent = padded;
    }

    function evaluateDemoPin() {
        if (!pinVerdict) return;
        pinVerdict.textContent = "";
        if (demoPinValue === "8056") {
            pinVerdict.className = "mt-3 p-3 rounded-3 border border-success bg-success bg-opacity-10 small";
            var okTitle = document.createElement("div");
            okTitle.className = "fw-bold text-success";
            okTitle.textContent = "GATE CLEARANCE GRANTED (Specimen)";
            var okSub = document.createElement("div");
            okSub.className = "text-dark mt-1";
            okSub.textContent = "Authorized Guest Credential · Block 5, Lot 12 · Marked USED (< 15s)";
            pinVerdict.appendChild(okTitle);
            pinVerdict.appendChild(okSub);
        } else if (demoPinValue.length === 4) {
            pinVerdict.className = "mt-3 p-3 rounded-3 border border-danger bg-danger bg-opacity-10 small";
            var denyTitle = document.createElement("div");
            denyTitle.className = "fw-bold text-danger";
            denyTitle.textContent = "GATE CLEARANCE DENIED (Specimen)";
            var denySub = document.createElement("div");
            denySub.className = "text-dark mt-1";
            denySub.textContent =
                "PIN " + demoPinValue.replace(/[^0-9]/g, "") + " not recognized. Try specimen PIN 8056.";
            pinVerdict.appendChild(denyTitle);
            pinVerdict.appendChild(denySub);
        } else {
            pinVerdict.className = "mt-3 p-3 rounded-3 border bg-light small text-muted";
            pinVerdict.textContent = "Enter 4 digits (try specimen PIN 8056) on the keypad above.";
        }
    }

    if (pinDisplay) {
        Array.prototype.slice.call(document.querySelectorAll("[data-demo-digit]")).forEach(function (keyBtn) {
            keyBtn.addEventListener("click", function () {
                if (demoPinValue.length >= 4) {
                    demoPinValue = "";
                }
                demoPinValue += keyBtn.getAttribute("data-demo-digit");
                renderDemoPin();
                if (demoPinValue.length === 4) {
                    evaluateDemoPin();
                } else if (pinVerdict) {
                    pinVerdict.className = "mt-3 p-3 rounded-3 border bg-light small text-muted";
                    pinVerdict.textContent = "Entering 4-digit PIN (" + demoPinValue.length + "/4)...";
                }
            });
        });

        var demoClearBtn = document.getElementById("skDemoPinClear");
        if (demoClearBtn) {
            demoClearBtn.addEventListener("click", function () {
                demoPinValue = "";
                renderDemoPin();
                evaluateDemoPin();
            });
        }

        var demoPresetBtn = document.getElementById("skDemoPinPreset");
        if (demoPresetBtn) {
            demoPresetBtn.addEventListener("click", function () {
                demoPinValue = "8056";
                renderDemoPin();
                evaluateDemoPin();
            });
        }
    }

    /* 7. Slice 05 Interactive Role-Isolated Portal Switcher */
    var roleCards = Array.prototype.slice.call(document.querySelectorAll("[data-role-trigger]"));
    var rolePanels = Array.prototype.slice.call(document.querySelectorAll("[data-role-panel]"));

    function activateRoleSpotlight(roleKey) {
        roleCards.forEach(function (card) {
            var isMatch = card.getAttribute("data-role-trigger") === roleKey;
            card.classList.toggle("is-selected", isMatch);
            card.setAttribute("aria-pressed", isMatch ? "true" : "false");
        });
        rolePanels.forEach(function (panel) {
            panel.hidden = panel.getAttribute("data-role-panel") !== roleKey;
        });
    }

    roleCards.forEach(function (card) {
        card.addEventListener("click", function () {
            activateRoleSpotlight(card.getAttribute("data-role-trigger"));
        });
        card.addEventListener("keydown", function (event) {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                activateRoleSpotlight(card.getAttribute("data-role-trigger"));
            }
        });
    });
})();

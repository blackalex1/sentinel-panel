/**
 * Server Sentinel Guardian - Interactive 60 FPS HTML5 Canvas Mascot Engine (Production)
 * Authentic High-Tech Datacenter Cyber Mecha Identity
 * Features:
 * - Active cooling turbines on lower cheeks with realistic RPM physics & inertia deceleration
 * - Clean dark tinted visor with polygonal neon HUD eyes, mouse gaze tracking, and smooth blinking
 * - Smooth, cinematic sleep (CRT standby slit, slow breath) and wakeup (quantum ignition flash)
 * - Titanium-clamped Diamond Quantum Arc Reactor with calm luminous breathing (no geometric warping)
 * - 3-tier angled telemetry chevron notches on upper cheek cowlings
 * - Multi-form-factor support ('blade', 'monolith', 'orbital', 'mecha')
 * - Electric EMP shockwave burst on click
 * - 100% static card position (no wobble / no tilt)
 */

import { t } from "../../i18n.js";

export class SentinelServerMascot {
    constructor(canvasId, containerId, formFactor = 'blade') {
        this.canvas = typeof canvasId === "string" ? document.getElementById(canvasId) : canvasId;
        this.container = typeof containerId === "string" ? document.getElementById(containerId) : containerId;
        if (!this.canvas) return;

        this.ctx = this.canvas.getContext("2d");
        this.isRunning = true;
        this.formFactor = formFactor;
        
        // Sleep & Wakeup Smooth Interpolation
        this.sleepProgress = 0.0;
        this.targetSleepProgress = 0.0;
        this.wakeFlash = 0.0;

        // Shock / EMP on Click
        this.isShocking = false;
        this.shockTimer = 0;
        this.shockDuration = 650;
        
        // Eye Dynamics
        this.eyeOpenness = 1.0;
        this.eyeTargetOpenness = 1.0;
        this.blinkTimer = 0;
        this.nextBlinkTime = performance.now() + 3000 + Math.random() * 4000;
        
        // Interactive Mouse Tracking Gaze
        this.gazeX = 0;
        this.gazeY = 0;
        this.targetGazeX = 0;
        this.targetGazeY = 0;
        this.lastMouseMoveTime = performance.now();
        this.isHovered = false;

        // Metrics Telemetry
        this.cpu = 0;
        this.ramPercent = 0;
        this.netSpeed = 0; // bytes/sec
        
        // Turbine Dynamics
        this.turbineAngle = 0;
        this.turbineRPM = 300;
        this.targetTurbineRPM = 300;

        // Timers & Physics
        this.startTime = performance.now();
        this.lastFrameTime = performance.now();
        this.animationFrameId = null;
        
        // Burst Particles
        this.shockParticles = [];
        this.electricArcs = [];
        this.onClickCallback = null;
        
        // Signature Matrix Emerald Color (#10B981)
        this.currentColor = { r: 16, g: 185, b: 129 };
        this.targetColor = { r: 16, g: 185, b: 129 };

        // --- Optimization: gradient cache (recreated only on canvas resize / tint bucket change) ---
        this._cachedChassisGrad = null;
        this._cachedChassisGradW = -1;
        this._cachedHaloGrad = null;
        this._cachedHaloKey = "";

        // --- Optimization: adaptive frame pacing & event-driven sleep / reduced-motion ---
        this._lastRenderTime = 0;
        this._frameTimerId = null;
        this._loopActive = false;
        this._reducedMotion = false;

        // --- Optimization: pause rendering when off-screen / tab hidden ---
        this._inViewport = true;
        this._isVisible = typeof document !== "undefined" ? !document.hidden : true;
        this._observer = null;

        this.init();
    }

    init() {
        this.resize();

        // Named handlers — stored as instance properties so destroy() can removeEventListener
        this._onResize = () => this.resize();
        this._syncVisibility = () => {
            const prevVisible = this._isVisible;
            const notHidden = typeof document === "undefined" || !document.hidden;
            this._isVisible = Boolean(this._inViewport && notHidden);
            if (!this._isVisible) {
                this._stopLoop();
            } else if (!prevVisible) {
                this.lastFrameTime = performance.now();
                this._requestRedraw();
            }
        };
        this._onMouseMove = (e) => {
            if (!this.canvas || !this.isRunning || this._reducedMotion) return;
            this.lastMouseMoveTime = performance.now();
            // Use cached rect — no forced layout recalculation on every pointer event
            const rect = this._canvasRect;
            if (!rect) return;
            const centerX = rect.left + rect.width / 2;
            const centerY = rect.top + rect.height / 2;

            const dx = (e.clientX - centerX) / (window.innerWidth / 2);
            const dy = (e.clientY - centerY) / (window.innerHeight / 2);

            this.targetGazeX = Math.max(-1, Math.min(1, dx * 1.4));
            this.targetGazeY = Math.max(-1, Math.min(1, dy * 1.4));
        };
        this._onMouseLeave = () => {
            this.targetGazeX = 0;
            this.targetGazeY = 0;
        };
        this._onVisibilityChange = () => {
            this._syncVisibility();
        };

        window.addEventListener("resize", this._onResize);
        window.addEventListener("mousemove", this._onMouseMove);
        window.addEventListener("mouseleave", this._onMouseLeave);

        const trackTarget = this.container || this.canvas;
        if (trackTarget) {
            this._onContainerEnter = () => {
                this.isHovered = true;
                if (this.isRunning && !this._reducedMotion) this.triggerMicroSparks(4);
            };
            this._onContainerLeave = () => { this.isHovered = false; };
            this._onContainerClick = () => {
                if (!this._reducedMotion) this.triggerShock();
                if (this.onClickCallback) this.onClickCallback();
            };
            trackTarget.addEventListener("mouseenter", this._onContainerEnter);
            trackTarget.addEventListener("mouseleave", this._onContainerLeave);
            trackTarget.addEventListener("click", this._onContainerClick);
            this._trackTarget = trackTarget;
        }

        // Pause rendering entirely when mascot is off-screen (sidebar scrolled away etc.)
        if (typeof IntersectionObserver !== 'undefined') {
            this._observer = new IntersectionObserver(
                (entries) => {
                    this._inViewport = Boolean(entries[0] && entries[0].isIntersecting);
                    this._syncVisibility();
                },
                { threshold: 0.01 }
            );
            this._observer.observe(this.canvas);
        }

        // Pause rendering when browser tab is hidden
        if (typeof document !== "undefined") {
            document.addEventListener('visibilitychange', this._onVisibilityChange);
        }

        this._syncVisibility();
        if (this._isVisible) {
            this.startLoop();
        }
    }

    setOnClick(cb) {
        this.onClickCallback = cb;
    }

    setFormFactor(ff) {
        if (['blade', 'monolith', 'orbital', 'mecha'].includes(ff)) {
            this.formFactor = ff;
            this.triggerMicroSparks(6);
        }
    }

    setReducedMotion(enabled) {
        const next = Boolean(enabled);
        if (this._reducedMotion === next) return;
        this._reducedMotion = next;
        if (next) {
            this._stopLoop();
            this.shockParticles = [];
            this.electricArcs = [];
            this.isShocking = false;
            this.wakeFlash = 0;
            this.targetGazeX = 0;
            this.targetGazeY = 0;
            this.gazeX = 0;
            this.gazeY = 0;
            this.sleepProgress = this.isRunning ? 0.0 : 1.0;
            this.targetSleepProgress = this.sleepProgress;
            this.eyeOpenness = this.isRunning ? 1.0 : 0.0;
            this.eyeTargetOpenness = this.eyeOpenness;
            this.currentColor = { ...this.targetColor };
            this.turbineRPM = this.targetTurbineRPM;
        } else {
            this.lastFrameTime = performance.now();
        }
        this._requestRedraw();
    }

    resize() {
        if (!this.canvas) return;
        const rect = this.canvas.getBoundingClientRect();
        const dpr = window.devicePixelRatio || 1;
        const size = Math.max(Math.min(rect.width || 140, rect.height || 140), 64);
        
        this.canvas.width = size * dpr;
        this.canvas.height = size * dpr;
        this.width = size;
        this.height = size;
        this.dpr = dpr;
        this._cachedChassisGradW = -1;
        this._cachedHaloKey = "";

        // Cache rect for mousemove — avoids forced layout recalculation on every pointer event
        this._canvasRect = this.canvas.getBoundingClientRect();
        this._requestRedraw();
    }

    setRunningState(running) {
        if (this.isRunning !== running) {
            this.isRunning = running;
            if (running) {
                if (!this._reducedMotion) {
                    this.wakeFlash = 1.0;
                    this.triggerMicroSparks(6);
                }
            } else {
                this.targetGazeX = 0;
                this.targetGazeY = 0.25;
            }
        }
        this.targetSleepProgress = running ? 0.0 : 1.0;
        this.eyeTargetOpenness = running ? 1.0 : 0.0;
        this.targetColor = running 
            ? (this.cpu > 80 ? { r: 239, g: 68, b: 68 } : { r: 16, g: 185, b: 129 })
            : { r: 139, g: 92, b: 246 };
        if (this._reducedMotion) {
            this.sleepProgress = this.targetSleepProgress;
            this.eyeOpenness = this.eyeTargetOpenness;
            this.currentColor = { ...this.targetColor };
            this.targetGazeX = 0;
            this.targetGazeY = 0;
            this.gazeX = 0;
            this.gazeY = 0;
        }
        this._requestRedraw();
    }

    setMetrics(cpu, ramPercent, speedUp, speedDown) {
        this.cpu = cpu || 0;
        this.ramPercent = ramPercent || 0;
        this.netSpeed = (speedUp || 0) + (speedDown || 0);

        if (this.isRunning) {
            this.targetTurbineRPM = 200 + (this.cpu / 100) * 2200;
            if (this.cpu > 80) {
                this.targetColor = { r: 239, g: 68, b: 68 };
            } else {
                this.targetColor = { r: 16, g: 185, b: 129 };
            }
        } else {
            this.targetTurbineRPM = 0;
        }

        if (this._reducedMotion) {
            this.currentColor = { ...this.targetColor };
            this.turbineRPM = this.targetTurbineRPM;
        }
        this._requestRedraw();
    }

    triggerMicroSparks(count = 4) {
        if (this._reducedMotion) return;
        for (let i = 0; i < count; i++) {
            const angle = Math.random() * Math.PI * 2;
            const speed = 15 + Math.random() * 25;
            this.shockParticles.push({
                x: 50 + (Math.random() - 0.5) * 24,
                y: 56 + (Math.random() - 0.5) * 24,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed,
                life: 0.5 + Math.random() * 0.3,
                size: 1.2 + Math.random() * 1.5,
                color: Math.random() > 0.5 ? "#22D3EE" : "#10B981"
            });
        }
        this._requestRedraw();
    }

    triggerShock() {
        if (this._reducedMotion) return;
        this.isShocking = true;
        this.shockTimer = performance.now();

        this.shockParticles = [];
        for (let i = 0; i < 22; i++) {
            const angle = (i / 22) * Math.PI * 2 + (Math.random() - 0.5) * 0.3;
            const speed = 35 + Math.random() * 55;
            this.shockParticles.push({
                x: 50,
                y: 56,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed,
                life: 1.0,
                size: 1.8 + Math.random() * 2.6,
                color: i % 2 === 0 ? "#22D3EE" : "#10B981"
            });
        }

        this.electricArcs = [];
        for (let k = 0; k < 3; k++) {
            this.electricArcs.push({ fromX: 20, fromY: 6, toX: 50, toY: 58, life: 0.45, color: "#22D3EE" });
            this.electricArcs.push({ fromX: 80, fromY: 6, toX: 50, toY: 58, life: 0.45, color: "#10B981" });
        }
        this._requestRedraw();
    }

    _stopLoop() {
        this._loopActive = false;
        if (this.animationFrameId) {
            cancelAnimationFrame(this.animationFrameId);
            this.animationFrameId = null;
        }
        if (this._frameTimerId) {
            clearTimeout(this._frameTimerId);
            this._frameTimerId = null;
        }
        if (this._sleepTimeoutId) {
            clearTimeout(this._sleepTimeoutId);
            this._sleepTimeoutId = null;
        }
    }

    _isSettledIdle() {
        if (this._reducedMotion) return true;
        if (this.isRunning) return false;
        return (
            this.sleepProgress > 0.985 &&
            this.shockParticles.length === 0 &&
            this.electricArcs.length === 0 &&
            !this.isShocking &&
            this.wakeFlash <= 0.01 &&
            Math.abs(this.currentColor.r - this.targetColor.r) < 1 &&
            Math.abs(this.currentColor.g - this.targetColor.g) < 1 &&
            Math.abs(this.currentColor.b - this.targetColor.b) < 1
        );
    }

    _requestRedraw() {
        if (!this.canvas || !this._isVisible) return;
        if (this._reducedMotion) {
            this._stopLoop();
            this.animationFrameId = requestAnimationFrame((now) => {
                this.animationFrameId = null;
                if (!this._isVisible) return;
                this.lastFrameTime = now;
                this._lastRenderTime = now;
                this.draw(now);
            });
            return;
        }
        if (!this._loopActive) {
            this.startLoop();
        } else if (this._frameTimerId) {
            clearTimeout(this._frameTimerId);
            this._frameTimerId = null;
            if (!this.animationFrameId) {
                this.startLoop();
            }
        }
    }

    startLoop() {
        if (!this.canvas || !this._isVisible) return;
        this._stopLoop();
        this._loopActive = true;

        const tick = (now) => {
            this.animationFrameId = null;
            if (!this._loopActive || !this._isVisible) {
                this._loopActive = false;
                return;
            }

            const dt = Math.min(Math.max((now - this.lastFrameTime) / 1000, 0), 0.1);
            this.lastFrameTime = now;
            this._lastRenderTime = now;

            if (!this._reducedMotion) {
                this.update(now, dt);
            }
            this.draw(now);

            if (this._isSettledIdle()) {
                this._loopActive = false;
                return;
            }

            // Pace timers with setTimeout before requestAnimationFrame so high-refresh displays
            // (120-165Hz) do not wake JS every 6-8ms just to skip frames.
            const hasEffects = (
                this.shockParticles.length > 0 ||
                this.electricArcs.length > 0 ||
                this.isShocking ||
                this.wakeFlash > 0.02
            );
            const isInteracting = this.isHovered || (now - this.lastMouseMoveTime < 2200);
            const targetInterval = hasEffects ? 33 : (isInteracting ? 45 : 120);

            this._frameTimerId = setTimeout(() => {
                this._frameTimerId = null;
                if (!this._loopActive || !this._isVisible) {
                    this._loopActive = false;
                    return;
                }
                this.animationFrameId = requestAnimationFrame(tick);
            }, targetInterval);
        };

        this.animationFrameId = requestAnimationFrame(tick);
    }

    destroy() {
        this._stopLoop();
        if (this._observer) {
            this._observer.disconnect();
        }
        // Remove all global listeners — prevents memory leaks on SPA navigation
        window.removeEventListener("resize", this._onResize);
        window.removeEventListener("mousemove", this._onMouseMove);
        window.removeEventListener("mouseleave", this._onMouseLeave);
        if (typeof document !== "undefined") {
            document.removeEventListener('visibilitychange', this._onVisibilityChange);
        }
        if (this._trackTarget) {
            this._trackTarget.removeEventListener("mouseenter", this._onContainerEnter);
            this._trackTarget.removeEventListener("mouseleave", this._onContainerLeave);
            this._trackTarget.removeEventListener("click", this._onContainerClick);
        }
    }

    update(now, dt) {
        // Sleep progress lerp
        const sleepTransitionSpeed = 3.5 * dt;
        this.sleepProgress += (this.targetSleepProgress - this.sleepProgress) * sleepTransitionSpeed;

        if (this.wakeFlash > 0) {
            this.wakeFlash = Math.max(0, this.wakeFlash - 2.2 * dt);
        }

        // Eye openness & blink
        if (this.isRunning && now > this.nextBlinkTime) {
            this.eyeTargetOpenness = 0.05;
            if (now > this.nextBlinkTime + 120) {
                this.eyeTargetOpenness = 1.0;
                this.nextBlinkTime = now + 2600 + Math.random() * 4200;
            }
        }

        const eyeSpeed = 4.5 * dt;
        this.eyeOpenness += (this.eyeTargetOpenness - this.eyeOpenness) * eyeSpeed;

        // Color interpolation
        const colorSpeed = 4.0 * dt;
        this.currentColor.r += (this.targetColor.r - this.currentColor.r) * colorSpeed;
        this.currentColor.g += (this.targetColor.g - this.currentColor.g) * colorSpeed;
        this.currentColor.b += (this.targetColor.b - this.currentColor.b) * colorSpeed;

        // Autonomous Idle Gaze Scan
        if (now - this.lastMouseMoveTime > 3000 && this.isRunning) {
            const idleCycle = Math.sin(now * 0.0012);
            this.targetGazeX = idleCycle * 0.45;
            this.targetGazeY = Math.cos(now * 0.0008) * 0.25;
        }

        // Smooth Gaze follow
        const gazeFollowSpeed = 6.0 * dt;
        this.gazeX += (this.targetGazeX - this.gazeX) * gazeFollowSpeed;
        this.gazeY += (this.targetGazeY - this.gazeY) * gazeFollowSpeed;

        // Turbine physical rotation & inertia
        const inertiaSpeed = (this.targetTurbineRPM < this.turbineRPM ? 1.8 : 3.5);
        this.turbineRPM += (this.targetTurbineRPM - this.turbineRPM) * (inertiaSpeed * dt);
        this.turbineAngle += (this.turbineRPM * 0.06) * dt;

        // Shock state timeout
        if (this.isShocking && now - this.shockTimer > this.shockDuration) {
            this.isShocking = false;
        }

        // Update shock particles
        for (let i = this.shockParticles.length - 1; i >= 0; i--) {
            const p = this.shockParticles[i];
            p.x += p.vx * dt;
            p.y += p.vy * dt;
            p.life -= 1.8 * dt;
            if (p.life <= 0) this.shockParticles.splice(i, 1);
        }

        for (let i = this.electricArcs.length - 1; i >= 0; i--) {
            this.electricArcs[i].life -= 3.0 * dt;
            if (this.electricArcs[i].life <= 0) this.electricArcs.splice(i, 1);
        }
    }

    draw(now) {
        const ctx = this.ctx;
        if (!ctx || !this.width) return;

        ctx.save();
        ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        ctx.scale(this.dpr, this.dpr);

        const w = this.width;
        const h = this.height;
        const s = Math.min(w, h) / 116;
        const fx = (x) => (x - 50) * s + w / 2;
        const fy = (y) => (y - 48) * s + h / 2;

        const isAwake = 1 - this.sleepProgress;
        const breatheFreq = 0.0022 * (1 - this.sleepProgress * 0.55);
        const breatheAmp = 1.5 * (1 - this.sleepProgress * 0.4);
        const breathe = this._reducedMotion ? 0 : Math.sin(now * breatheFreq) * breatheAmp;

        let shockOffsetY = 0;
        if (this.isShocking) {
            const progress = (now - this.shockTimer) / this.shockDuration;
            shockOffsetY = Math.sin(progress * Math.PI * 4) * (1 - progress) * 3.5;
        }

        const mainR = Math.round(this.currentColor.r);
        const mainG = Math.round(this.currentColor.g);
        const mainB = Math.round(this.currentColor.b);
        const signatureEmerald = "#10B981";
        const accentCyan = "#22D3EE";
        const armorBorderColor = this.isRunning ? (this.cpu > 80 ? "#EF4444" : signatureEmerald) : "#8B5CF6";

        // 1. Cached Radial Ambient Halo (no per-frame gradient allocation or shadowBlur)
        const haloKey = `${w}:${Math.round(this.sleepProgress * 10)}:${mainR >> 3},${mainG >> 3},${mainB >> 3}`;
        if (this._cachedHaloKey !== haloKey || !this._cachedHaloGrad) {
            const haloAlpha = 0.22 * isAwake + 0.06 * this.sleepProgress;
            const halo = ctx.createRadialGradient(0, 0, 8 * s, 0, 0, 48 * s);
            halo.addColorStop(0, `rgba(${mainR}, ${mainG}, ${mainB}, ${haloAlpha})`);
            halo.addColorStop(0.6, `rgba(34, 211, 238, ${0.08 * isAwake + 0.02 * this.sleepProgress})`);
            halo.addColorStop(1, "rgba(0, 0, 0, 0)");
            this._cachedHaloGrad = halo;
            this._cachedHaloKey = haloKey;
        }
        ctx.save();
        ctx.translate(fx(50), fy(52 + shockOffsetY));
        ctx.fillStyle = this._cachedHaloGrad;
        ctx.beginPath();
        ctx.arc(0, 0, 48 * s, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // 2. Beacons & Radio Wave Pulses (no shadowBlur Gaussian pass)
        ctx.save();
        ctx.fillStyle = "#1e293b";
        ctx.strokeStyle = `rgba(34, 211, 238, ${0.5 * isAwake + 0.2 * this.sleepProgress})`;
        ctx.lineWidth = 1.2 * s;
        ctx.beginPath();
        ctx.moveTo(fx(24), fy(24 + shockOffsetY));
        ctx.lineTo(fx(20), fy(6 + shockOffsetY));
        ctx.lineTo(fx(32), fy(14 + shockOffsetY));
        ctx.closePath();
        ctx.moveTo(fx(76), fy(24 + shockOffsetY));
        ctx.lineTo(fx(80), fy(6 + shockOffsetY));
        ctx.lineTo(fx(68), fy(14 + shockOffsetY));
        ctx.closePath();
        ctx.fill();
        ctx.stroke();

        const beaconColor = this.isRunning ? (this.cpu > 80 ? "#EF4444" : accentCyan) : "#8B5CF6";
        ctx.fillStyle = beaconColor;
        ctx.globalAlpha = 0.24 * (0.6 + 0.4 * isAwake);
        ctx.beginPath();
        ctx.arc(fx(20), fy(6 + shockOffsetY), 4.4 * s, 0, Math.PI * 2);
        ctx.arc(fx(80), fy(6 + shockOffsetY), 4.4 * s, 0, Math.PI * 2);
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.beginPath();
        ctx.arc(fx(20), fy(6 + shockOffsetY), 2.4 * s, 0, Math.PI * 2);
        ctx.arc(fx(80), fy(6 + shockOffsetY), 2.4 * s, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        if (isAwake > 0.05 && !this._reducedMotion) {
            const waveSpeed = 0.002 + Math.min((this.netSpeed || 0) / (1024 * 400), 0.006);
            const wavePhase = (now * waveSpeed) % 1;
            const waveAlpha = (0.25 + Math.min((this.netSpeed || 0) / (1024 * 1000), 0.5)) * isAwake * (1 - wavePhase);
            ctx.save();
            ctx.strokeStyle = `rgba(34, 211, 238, ${waveAlpha})`;
            ctx.lineWidth = 1.3 * s;
            ctx.beginPath();
            ctx.arc(fx(20), fy(6 + shockOffsetY), 3.0 * s + wavePhase * 7.5 * s, 0, Math.PI * 2);
            ctx.arc(fx(80), fy(6 + shockOffsetY), 3.0 * s + wavePhase * 7.5 * s, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();
        }

        // 3. Chassis Armor Silhouette
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(fx(50), fy(12 + shockOffsetY));
        ctx.lineTo(fx(74), fy(16 + shockOffsetY));
        ctx.lineTo(fx(88), fy(34 + shockOffsetY));
        ctx.lineTo(fx(80), fy(68 + shockOffsetY));
        ctx.lineTo(fx(50), fy(94 + shockOffsetY));
        ctx.lineTo(fx(20), fy(68 + shockOffsetY));
        ctx.lineTo(fx(12), fy(34 + shockOffsetY));
        ctx.lineTo(fx(26), fy(16 + shockOffsetY));
        ctx.closePath();

        // Cache chassis gradient — recreate only when canvas size changes (not every frame)
        if (this._cachedChassisGradW !== this.width) {
            const g = ctx.createLinearGradient(fx(50), fy(12), fx(50), fy(94));
            g.addColorStop(0, "#111827");
            g.addColorStop(0.5, "#091811");
            g.addColorStop(1, "#030a06");
            this._cachedChassisGrad = g;
            this._cachedChassisGradW = this.width;
        }
        ctx.fillStyle = this._cachedChassisGrad;
        ctx.fill();

        ctx.strokeStyle = armorBorderColor;
        ctx.lineJoin = "round";
        ctx.globalAlpha = 0.22 * (0.6 + 0.4 * isAwake);
        ctx.lineWidth = (7.4 * isAwake + 5.6 * this.sleepProgress) * s;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.lineWidth = 4.5 * s;
        ctx.stroke();

        ctx.fillStyle = `rgba(16, 185, 129, ${0.45 * isAwake + 0.15 * this.sleepProgress})`;
        ctx.beginPath();
        ctx.moveTo(fx(12), fy(34 + shockOffsetY));
        ctx.lineTo(fx(32), fy(48 + shockOffsetY));
        ctx.lineTo(fx(30), fy(76 + shockOffsetY));
        ctx.lineTo(fx(20), fy(68 + shockOffsetY));
        ctx.closePath();
        ctx.moveTo(fx(88), fy(34 + shockOffsetY));
        ctx.lineTo(fx(68), fy(48 + shockOffsetY));
        ctx.lineTo(fx(70), fy(76 + shockOffsetY));
        ctx.lineTo(fx(80), fy(68 + shockOffsetY));
        ctx.closePath();
        ctx.fill();
        ctx.restore();

        // 4. Upper Cheek Telemetry Chevrons
        const kbps = (this.netSpeed || 0) / 1024;
        const level = this.isRunning ? (kbps > 2000 ? 3 : (kbps > 400 ? 2 : (kbps > 50 ? 1 : 0))) : 0;

        ctx.save();
        for (let i = 0; i < 3; i++) {
            const isActive = i < level && isAwake > 0.3;
            const glyphAlpha = (isActive ? 0.95 : 0.15) * isAwake + 0.05 * this.sleepProgress;
            // No shadowBlur on chevrons — tiny shapes, cost >> visual benefit.
            // Use pure bright fill for active state instead.
            ctx.fillStyle = isActive ? "#22D3EE" : `rgba(255, 255, 255, ${glyphAlpha})`;
            ctx.shadowColor = "transparent";
            ctx.shadowBlur = 0;

            ctx.beginPath();
            ctx.moveTo(fx(19 + i * 1.5), fy(35 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(23.5 + i * 1.5), fy(35 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(22 + i * 1.5), fy(37.2 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(17.5 + i * 1.5), fy(37.2 + i * 5.2 + shockOffsetY));
            ctx.closePath();
            ctx.fill();

            ctx.beginPath();
            ctx.moveTo(fx(81 - i * 1.5), fy(35 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(76.5 - i * 1.5), fy(35 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(78 - i * 1.5), fy(37.2 + i * 5.2 + shockOffsetY));
            ctx.lineTo(fx(82.5 - i * 1.5), fy(37.2 + i * 5.2 + shockOffsetY));
            ctx.closePath();
            ctx.fill();
        }
        ctx.restore();

        // 5. Active Cooling Turbines (Y = 62)
        const drawTurbine = (tx, ty) => {
            ctx.save();
            ctx.fillStyle = "#090d16";
            ctx.strokeStyle = this.isRunning ? (this.cpu > 80 ? "#EF4444" : "#334155") : "#1e293b";
            ctx.lineWidth = 1.2 * s;
            ctx.beginPath();
            ctx.arc(fx(tx), fy(ty + shockOffsetY), 6.5 * s, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();

            const intakeGlow = isAwake * (this.turbineRPM / 2400) * 10;
            if (intakeGlow > 0.5) {
                const intakeColor = this.cpu > 80 ? "#EF4444" : accentCyan;
                ctx.strokeStyle = intakeColor;
                ctx.lineWidth = 2.4 * s;
                ctx.globalAlpha = 0.22;
                ctx.beginPath();
                ctx.arc(fx(tx), fy(ty + shockOffsetY), 5.8 * s, 0, Math.PI * 2);
                ctx.stroke();
                ctx.lineWidth = 0.9 * s;
                ctx.globalAlpha = 0.95;
                ctx.stroke();
                ctx.globalAlpha = 1;
            }

            ctx.save();
            ctx.translate(fx(tx), fy(ty + shockOffsetY));
            ctx.rotate(this.turbineAngle * (tx < 50 ? 1 : -1));
            ctx.strokeStyle = this.isRunning ? (this.cpu > 80 ? "#EF4444" : "#22D3EE") : "#8B5CF6";
            ctx.lineWidth = 1.4 * s;
            for (let b = 0; b < 4; b++) {
                ctx.beginPath();
                ctx.moveTo(0, 0);
                const angle = (b * Math.PI) / 2;
                ctx.lineTo(Math.cos(angle) * 5.0 * s, Math.sin(angle) * 5.0 * s);
                ctx.stroke();
            }
            ctx.restore();

            ctx.fillStyle = "#FFFFFF";
            ctx.beginPath();
            ctx.arc(fx(tx), fy(ty + shockOffsetY), 1.2 * s, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
        };

        drawTurbine(22, 62);
        drawTurbine(78, 62);

        // 6. Clean Tinted Visor Screen & Polygonal Cyber Eyes
        ctx.save();
        ctx.fillStyle = "rgba(2, 6, 23, 0.75)";
        ctx.beginPath();
        ctx.moveTo(fx(26), fy(29 + shockOffsetY));
        ctx.lineTo(fx(74), fy(29 + shockOffsetY));
        ctx.lineTo(fx(74), fy(47 + shockOffsetY));
        ctx.lineTo(fx(50), fy(53 + shockOffsetY));
        ctx.lineTo(fx(26), fy(47 + shockOffsetY));
        ctx.closePath();
        ctx.fill();
        ctx.restore();

        const eyeOffsetGx = this.gazeX * 3.5 * s * isAwake;
        const eyeOffsetGy = this.gazeY * 2.5 * s * isAwake + breathe * 0.3;
        const currentAperture = Math.max(0.08, this.eyeOpenness * isAwake);

        ctx.save();
        const eyeColor = this.isRunning ? (this.cpu > 80 ? "#EF4444" : accentCyan) : "#8B5CF6";
        ctx.fillStyle = eyeColor;
        ctx.strokeStyle = eyeColor;
        ctx.lineJoin = "round";

        if (currentAperture > 0.18) {
            const drawSharpEyePath = (x1, x2, x3, x4, yTop) => {
                ctx.beginPath();
                ctx.moveTo(x1, yTop);
                ctx.lineTo(x2, yTop);
                ctx.lineTo(x3, yTop + 7.2 * s * currentAperture);
                ctx.lineTo(x4, yTop + 7.2 * s * currentAperture);
                ctx.closePath();
                ctx.globalAlpha = 0.22;
                ctx.lineWidth = 3.2 * s;
                ctx.stroke();
                ctx.globalAlpha = 1;
                ctx.fill();
            };
            // Left & Right Sharp Eyes
            drawSharpEyePath(
                fx(28) + eyeOffsetGx, fx(43) + eyeOffsetGx,
                fx(41) + eyeOffsetGx, fx(30) + eyeOffsetGx,
                fy(34 + shockOffsetY) + eyeOffsetGy
            );
            drawSharpEyePath(
                fx(57) + eyeOffsetGx, fx(72) + eyeOffsetGx,
                fx(70) + eyeOffsetGx, fx(59) + eyeOffsetGx,
                fy(34 + shockOffsetY) + eyeOffsetGy
            );
        } else {
            // Sleep Standby Slits
            ctx.strokeStyle = this.isRunning ? accentCyan : "#8B5CF6";
            const slitWidth = (2.2 * this.sleepProgress + 1.2 * isAwake) * s;
            ctx.beginPath();
            ctx.moveTo(fx(29) + eyeOffsetGx, fy(38 + shockOffsetY) + eyeOffsetGy);
            ctx.lineTo(fx(42) + eyeOffsetGx, fy(38 + shockOffsetY) + eyeOffsetGy);
            ctx.moveTo(fx(58) + eyeOffsetGx, fy(38 + shockOffsetY) + eyeOffsetGy);
            ctx.lineTo(fx(71) + eyeOffsetGx, fy(38 + shockOffsetY) + eyeOffsetGy);
            ctx.globalAlpha = 0.22;
            ctx.lineWidth = slitWidth + 2.4 * s;
            ctx.stroke();
            ctx.globalAlpha = 1;
            ctx.lineWidth = slitWidth;
            ctx.stroke();
        }
        ctx.restore();

        // 7. Titanium-Clamped Diamond Quantum Arc Reactor
        const breathFreqCore = 0.0018 * isAwake + 0.0008 * this.sleepProgress;
        const glowIntensity = this._reducedMotion ? 0.5 : (Math.sin(now * breathFreqCore) * 0.5 + 0.5);
        const coreColor = this.isRunning ? (this.cpu > 80 ? "#EF4444" : signatureEmerald) : "#8B5CF6";
        const centerY = 58;

        ctx.save();
        // Titanium Clamps
        ctx.fillStyle = "#1e293b";
        ctx.strokeStyle = "rgba(255, 255, 255, 0.2)";
        ctx.lineWidth = 0.8 * s;
        ctx.beginPath();
        ctx.rect(fx(46), fy(centerY - 17 + shockOffsetY), 8 * s, 3.5 * s);
        ctx.rect(fx(46), fy(centerY + 22 + shockOffsetY), 8 * s, 3.5 * s);
        ctx.fill();
        ctx.stroke();

        // Outer Solid Diamond Shell (no shadowBlur Gaussian pass)
        ctx.fillStyle = coreColor;
        ctx.strokeStyle = coreColor;
        ctx.lineJoin = "round";
        ctx.beginPath();
        ctx.moveTo(fx(50), fy(centerY - 14 + shockOffsetY));
        ctx.lineTo(fx(64), fy(centerY + shockOffsetY));
        ctx.lineTo(fx(50), fy(centerY + 22 + shockOffsetY));
        ctx.lineTo(fx(36), fy(centerY + shockOffsetY));
        ctx.closePath();
        ctx.globalAlpha = Math.min(0.45, (0.2 + 0.1 * glowIntensity * isAwake + this.wakeFlash * 0.25));
        ctx.lineWidth = (3.4 + this.wakeFlash * 2.5) * s;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fill();

        // Inner Quantum Prism
        const prismColor = this.isRunning ? (this.cpu > 80 ? "#FFA3A3" : accentCyan) : "#A78BFA";
        ctx.fillStyle = prismColor;
        ctx.strokeStyle = prismColor;
        ctx.beginPath();
        ctx.moveTo(fx(50), fy(centerY - 8 + shockOffsetY));
        ctx.lineTo(fx(58), fy(centerY + shockOffsetY));
        ctx.lineTo(fx(50), fy(centerY + 15 + shockOffsetY));
        ctx.lineTo(fx(42), fy(centerY + shockOffsetY));
        ctx.closePath();
        ctx.globalAlpha = 0.22;
        ctx.lineWidth = 2.4 * s;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fill();

        // White Radiant Singularity Heart (Ignition flash on wakeup)
        const heartAlpha = 0.75 + glowIntensity * 0.25 * isAwake + this.wakeFlash * 0.8;
        ctx.fillStyle = `rgba(255, 255, 255, ${Math.min(1.0, heartAlpha)})`;
        ctx.strokeStyle = "#FFFFFF";
        ctx.beginPath();
        ctx.moveTo(fx(50), fy(centerY - 4 + shockOffsetY));
        ctx.lineTo(fx(54), fy(centerY + shockOffsetY));
        ctx.lineTo(fx(50), fy(centerY + 6 + shockOffsetY));
        ctx.lineTo(fx(46), fy(centerY + shockOffsetY));
        ctx.closePath();
        ctx.globalAlpha = Math.min(0.5, 0.24 + this.wakeFlash * 0.26);
        ctx.lineWidth = 2.2 * s;
        ctx.stroke();
        ctx.globalAlpha = 1;
        ctx.fill();
        ctx.restore();

        // 8. Electric Arcs & Click EMP Burst
        if (this.electricArcs.length > 0) {
            ctx.save();
            ctx.lineCap = "round";
            for (const arc of this.electricArcs) {
                const arcAlpha = Math.max(0, arc.life);
                ctx.strokeStyle = arc.color;
                ctx.beginPath();
                ctx.moveTo(fx(arc.fromX), fy(arc.fromY + shockOffsetY));
                const midX = (arc.fromX + arc.toX) / 2 + (Math.random() - 0.5) * 8;
                const midY = (arc.fromY + arc.toY) / 2 + (Math.random() - 0.5) * 8;
                ctx.lineTo(fx(midX), fy(midY + shockOffsetY));
                ctx.lineTo(fx(arc.toX), fy(arc.toY + shockOffsetY));
                ctx.lineWidth = 3.4 * s;
                ctx.globalAlpha = arcAlpha * 0.28;
                ctx.stroke();
                ctx.lineWidth = 1.5 * s;
                ctx.globalAlpha = arcAlpha;
                ctx.stroke();
            }
            ctx.restore();
        }

        if (this.shockParticles.length > 0) {
            ctx.save();
            for (const p of this.shockParticles) {
                const pAlpha = Math.max(0, p.life);
                const px = fx(p.x);
                const py = fy(p.y);
                ctx.fillStyle = p.color;
                ctx.globalAlpha = pAlpha * 0.25;
                ctx.beginPath();
                ctx.arc(px, py, p.size * 2.1 * s, 0, Math.PI * 2);
                ctx.fill();
                ctx.globalAlpha = pAlpha;
                ctx.beginPath();
                ctx.arc(px, py, p.size * s, 0, Math.PI * 2);
                ctx.fill();
            }
            ctx.restore();
        }

        ctx.restore();
    }
}

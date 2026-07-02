/**
 * app.js — NeuroRCA Frontend Logic (v2 — SaaS Production)
 *
 * Features:
 *  - LangGraph agent step progress animation
 *  - BYOK settings panel (localStorage persistence)
 *  - Ragas score display in Evaluation tab
 *  - Plan badge + usage bar + upgrade banner
 *  - Stripe checkout flow
 *  - Result chips (confidence, trace, grounding)
 */

document.addEventListener('DOMContentLoaded', () => {

    // ── State ────────────────────────────────────────────────────────────────
    let currentAnalysisId = null;
    let currentSymptoms = '';
    let currentDiagnosis = '';
    let settings = loadSettings();

    // ── DOM: Navigation ──────────────────────────────────────────────────────
    const navItems = document.querySelectorAll('.nav-item');
    const sections = document.querySelectorAll('.view-section');
    const pageTitle = document.getElementById('page-title');
    const pageSubtitle = document.getElementById('page-subtitle');

    const TAB_META = {
        analyzer:   { title: 'Root Cause Analyzer',     subtitle: 'Agentic LangGraph · Qdrant Cloud · Multi-Model' },
        evaluation: { title: 'Evaluation Dashboard',    subtitle: 'Powered by Ragas — automated RAG quality scoring' },
        feedback:   { title: 'Feedback Review Queue',   subtitle: 'Approve corrections to improve the knowledge base' },
        stats:      { title: 'System Telemetry',        subtitle: 'Qdrant vector DB · Feedback pipeline metrics' },
        pricing:    { title: 'Upgrade to Pro',          subtitle: 'Unlimited analyses · Priority queue · Export reports' },
    };

    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const tabId = item.getAttribute('data-tab');
            switchTab(tabId);
        });
    });

    window.switchTab = function(tabId) {
        navItems.forEach(n => n.classList.remove('active'));
        document.getElementById(`nav-${tabId}`)?.classList.add('active');

        // Toggle active class (CSS: .view-section.active { display: block })
        sections.forEach(s => s.classList.remove('active'));
        document.getElementById(tabId)?.classList.add('active');

        const meta = TAB_META[tabId] || {};
        pageTitle.textContent = meta.title || tabId;
        pageSubtitle.textContent = meta.subtitle || '';

        if (tabId === 'stats')      loadStats();
        if (tabId === 'feedback')   loadPendingFeedback();
        if (tabId === 'evaluation') loadEvaluationSummary();
    };

    // ── DOM: Analyzer ────────────────────────────────────────────────────────
    const analyzeBtn       = document.getElementById('analyze-btn');
    const symptomsInput    = document.getElementById('symptoms-input');
    const loadingState     = document.getElementById('loading-state');
    const resultsContainer = document.getElementById('results-container');
    const diagnosisText    = document.getElementById('diagnosis-text');
    const resultChips      = document.getElementById('result-chips');
    const btnThumbUp       = document.getElementById('btn-thumb-up');
    const btnThumbDown     = document.getElementById('btn-thumb-down');
    const upgradeBanner    = document.getElementById('upgrade-banner');
    const bannerText       = document.getElementById('banner-text');

    // ── DOM: Settings Panel ──────────────────────────────────────────────────
    const settingsPanel   = document.getElementById('settings-panel');
    const settingsOverlay = document.getElementById('settings-overlay');
    const providerTabs    = document.querySelectorAll('.provider-tab');
    const modelSelect     = document.getElementById('settings-model');
    const apiKeyInput     = document.getElementById('settings-api-key');
    const emailInput      = document.getElementById('settings-email');

    // ── DOM: Modal ───────────────────────────────────────────────────────────
    const modal           = document.getElementById('correction-modal');
    const btnCloseModal   = document.getElementById('close-modal');
    const btnCancelModal  = document.getElementById('btn-cancel-correction');
    const btnSubmitModal  = document.getElementById('btn-submit-correction');

    // ── Settings Persistence ─────────────────────────────────────────────────

    function loadSettings() {
        try {
            return JSON.parse(localStorage.getItem('neurorca_settings') || '{}');
        } catch { return {}; }
    }

    function saveSettings() {
        settings.provider = document.querySelector('.provider-tab.active')?.dataset.provider || 'google';
        settings.model    = modelSelect.value;
        settings.api_key  = apiKeyInput.value.trim() || null;
        settings.email    = emailInput.value.trim() || 'anonymous@demo.app';
        localStorage.setItem('neurorca_settings', JSON.stringify(settings));
        return settings;
    }

    function applySettingsToUI() {
        // Provider tabs
        providerTabs.forEach(t => {
            t.classList.toggle('active', t.dataset.provider === (settings.provider || 'google'));
        });
        updateModelOptions(settings.provider || 'google');
        if (settings.model) modelSelect.value = settings.model;
        apiKeyInput.value = settings.api_key || '';
        emailInput.value  = settings.email || '';
        updateProviderChips();
    }

    async function updateModelOptions(provider) {
        try {
            const resp = await fetch('/api/providers');
            const data = await resp.json();
            const models = data[provider] || [];
            modelSelect.innerHTML = models.map(m => `<option value="${m}">${m}</option>`).join('');
            if (settings.model && models.includes(settings.model)) {
                modelSelect.value = settings.model;
            }
        } catch {
            modelSelect.innerHTML = '<option>Default</option>';
        }
    }

    function updateProviderChips() {
        const p = settings.provider || 'google';
        const m = settings.model || '';
        const providerLabel = { google: 'Google Gemini', openai: 'OpenAI', anthropic: 'Anthropic' }[p] || p;
        const iconClass = { google: 'fa-brands fa-google', openai: 'fa-solid fa-robot', anthropic: 'fa-solid fa-a' }[p];

        const chipHTML = `<i class="${iconClass}"></i> <span>${providerLabel}${m ? ' · ' + m : ''}</span>`;
        document.getElementById('header-provider-chip').innerHTML = chipHTML;
        document.getElementById('meta-provider-chip').innerHTML = chipHTML;
    }

    // Settings panel open/close
    function openSettings() {
        settingsPanel.classList.add('open');
        settingsOverlay.classList.add('visible');
    }
    function closeSettings() {
        settingsPanel.classList.remove('open');
        settingsOverlay.classList.remove('visible');
    }

    document.getElementById('btn-settings').addEventListener('click', openSettings);
    document.getElementById('btn-header-settings').addEventListener('click', openSettings);
    document.getElementById('btn-close-settings').addEventListener('click', closeSettings);
    settingsOverlay.addEventListener('click', closeSettings);

    // Provider tab switching
    providerTabs.forEach(tab => {
        tab.addEventListener('click', () => {
            providerTabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            updateModelOptions(tab.dataset.provider);
        });
    });

    // API key toggle visibility
    document.getElementById('btn-toggle-key').addEventListener('click', () => {
        const isPassword = apiKeyInput.type === 'password';
        apiKeyInput.type = isPassword ? 'text' : 'password';
        document.querySelector('#btn-toggle-key i').className = isPassword ? 'fa-solid fa-eye-slash' : 'fa-solid fa-eye';
    });

    document.getElementById('btn-save-settings').addEventListener('click', () => {
        const s = saveSettings();
        updateProviderChips();
        closeSettings();
        showToast(`Settings saved — using ${s.provider} / ${s.model || 'default'}`, 'success');
        // Refresh billing status with new email
        loadBillingStatus();
    });

    document.getElementById('btn-clear-settings').addEventListener('click', () => {
        localStorage.removeItem('neurorca_settings');
        settings = {};
        apiKeyInput.value = '';
        emailInput.value = '';
        providerTabs.forEach(t => t.classList.toggle('active', t.dataset.provider === 'google'));
        updateModelOptions('google');
        updateProviderChips();
        showToast('Settings cleared', 'info');
    });

    // Dismiss upgrade banner
    document.getElementById('btn-dismiss-banner')?.addEventListener('click', () => {
        upgradeBanner.classList.add('hidden');
    });

    // ── Analyze ──────────────────────────────────────────────────────────────

    const AGENT_STEPS = ['retrieve', 'grade', 'analyze', 'verify', 'finalize'];

    function animateAgentSteps() {
        let idx = 0;
        const stepEls = AGENT_STEPS.map(s => document.getElementById(`step-${s}`));
        stepEls.forEach((el, i) => el?.classList.toggle('dim', i !== 0));
        
        const interval = setInterval(() => {
            if (idx < stepEls.length) {
                stepEls[idx]?.classList.add('active');
                stepEls[idx]?.classList.remove('dim');
                if (idx > 0) stepEls[idx - 1]?.classList.add('done');
            }
            idx++;
            if (idx >= stepEls.length) clearInterval(interval);
        }, 800);
        return interval;
    }

    analyzeBtn.addEventListener('click', async () => {
        const symptoms = symptomsInput.value.trim();
        if (!symptoms) { showToast('Please enter incident symptoms.', 'error'); return; }

        analyzeBtn.disabled = true;
        resultsContainer.classList.add('hidden');
        loadingState.classList.remove('hidden');
        currentSymptoms = symptoms;

        // Reset step indicators
        AGENT_STEPS.forEach(s => {
            const el = document.getElementById(`step-${s}`);
            el?.classList.remove('active', 'done');
        });

        const stepInterval = animateAgentSteps();

        try {
            const payload = {
                symptoms,
                user_email: settings.email || 'anonymous@demo.app',
                provider:   settings.provider || 'google',
                api_key:    settings.api_key || null,
                model:      settings.model || null,
            };

            const response = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });

            clearInterval(stepInterval);

            if (response.status === 429) {
                const err = await response.json();
                showToast(err.detail?.message || 'Daily limit reached. Upgrade to Pro.', 'error');
                upgradeBanner.classList.remove('hidden');
                bannerText.textContent = `Daily limit of ${err.detail?.limit || 10} free analyses reached.`;
                return;
            }

            if (!response.ok) throw new Error('Analysis failed');

            const data = await response.json();
            currentAnalysisId = data.analysis_id;
            currentDiagnosis  = data.diagnosis;

            // Render markdown
            diagnosisText.innerHTML = marked.parse(currentDiagnosis);

            // Result chips
            renderResultChips(data);

            // Reset feedback
            btnThumbUp.classList.remove('voted');
            btnThumbDown.classList.remove('voted');
            btnThumbUp.disabled = false;
            btnThumbDown.disabled = false;

            loadingState.classList.add('hidden');
            resultsContainer.classList.remove('hidden');
            showToast('Analysis complete', 'success');

            // Update usage bar
            updateUsageBar(data.plan, data.usage_today, data.remaining);

            // Show banner if nearing limit
            if (data.plan === 'free' && data.remaining <= 2 && data.remaining > 0) {
                bannerText.textContent = `${data.usage_today} of ${data.usage_today + data.remaining} free analyses used today.`;
                upgradeBanner.classList.remove('hidden');
            }

        } catch (error) {
            clearInterval(stepInterval);
            console.error(error);
            loadingState.classList.add('hidden');
            showToast('Error connecting to analyzer backend.', 'error');
        } finally {
            analyzeBtn.disabled = false;
        }
    });

    function renderResultChips(data) {
        const confidence = data.confidence || 'medium';
        const grounded   = data.is_grounded !== false;
        const trace      = (data.node_trace || []).join(' → ');

        const confColor = { high: '#6ee7b7', medium: '#fcd34d', low: '#fca5a5' }[confidence] || '#fcd34d';

        resultChips.innerHTML = `
            <span class="result-chip" style="border-color: ${confColor}; color: ${confColor}">
                <i class="fa-solid fa-gauge-high"></i> ${confidence.charAt(0).toUpperCase() + confidence.slice(1)} Confidence
            </span>
            <span class="result-chip ${grounded ? 'chip-green' : 'chip-orange'}">
                <i class="fa-solid fa-${grounded ? 'shield-check' : 'triangle-exclamation'}"></i>
                ${grounded ? 'Grounded' : 'Partially Grounded'}
            </span>
            <span class="result-chip chip-dim" title="Agent execution trace">
                <i class="fa-solid fa-diagram-project"></i> ${trace || 'N/A'}
            </span>
        `;
    }

    // ── Billing + Usage ──────────────────────────────────────────────────────

    function updateUsageBar(plan, usageToday, remaining) {
        const planBadge  = document.getElementById('plan-badge');
        const planLabel  = document.getElementById('plan-label');
        const usageCnt   = document.getElementById('usage-count');
        const usageFill  = document.getElementById('usage-fill');
        const usageWrap  = document.getElementById('usage-bar-wrap');

        if (plan === 'pro') {
            planBadge.className = 'plan-badge pro';
            planLabel.textContent = 'Pro Plan ✨';
            usageWrap.style.display = 'none';
        } else {
            planBadge.className = 'plan-badge';
            planLabel.textContent = 'Free Plan';
            usageWrap.style.display = '';
            const limit = usageToday + remaining;
            usageCnt.textContent = `${usageToday} / ${limit}`;
            const pct = limit > 0 ? (usageToday / limit) * 100 : 0;
            usageFill.style.width = `${Math.min(100, pct)}%`;
            usageFill.className = 'usage-fill' + (pct >= 80 ? ' warn' : '');
        }
    }

    async function loadBillingStatus() {
        const email = settings.email || 'anonymous@demo.app';
        try {
            const resp = await fetch(`/api/billing/status?user_email=${encodeURIComponent(email)}`);
            if (!resp.ok) return;
            const data = await resp.json();
            updateUsageBar(data.plan, data.usage_today, data.remaining);
        } catch {}
    }

    // ── Evaluation Tab ───────────────────────────────────────────────────────

    window.loadEvaluationSummary = async function() {
        try {
            const resp = await fetch('/api/evaluations/summary');
            if (!resp.ok) return;
            const data = await resp.json();

            if (data.total_evaluations === 0) {
                document.getElementById('eval-empty').style.display = 'flex';
                return;
            }
            document.getElementById('eval-empty').style.display = 'none';

            const setScore = (id, barId, value) => {
                const el = document.getElementById(id);
                const bar = document.getElementById(barId);
                if (value !== null && value !== undefined) {
                    el.textContent = (value * 100).toFixed(1) + '%';
                    bar.style.width = (value * 100) + '%';
                    bar.style.opacity = '1';
                } else {
                    el.textContent = '--';
                    bar.style.width = '0';
                }
            };

            setScore('score-faithfulness', 'bar-faithfulness', data.avg_faithfulness);
            setScore('score-relevancy',    'bar-relevancy',    data.avg_answer_relevancy);
            setScore('score-precision',    'bar-precision',    data.avg_context_precision);

            document.getElementById('eval-total').textContent = data.total_evaluations;

            if (data.last_updated) {
                const dt = new Date(data.last_updated);
                document.getElementById('eval-last-updated').textContent = dt.toLocaleString();
            }

            // Update sidebar badge with faithfulness score
            if (data.avg_faithfulness !== null) {
                const badge = document.getElementById('eval-badge');
                badge.textContent = (data.avg_faithfulness * 100).toFixed(0) + '%';
                badge.style.display = 'inline-flex';
                badge.style.background = scoreColor(data.avg_faithfulness);
            }

        } catch (err) {
            console.error('Failed to load evaluation summary', err);
        }
    };

    function scoreColor(score) {
        if (score >= 0.8) return '#059669';
        if (score >= 0.6) return '#d97706';
        return '#dc2626';
    }

    // ── Stats Tab ────────────────────────────────────────────────────────────

    window.loadStats = async function() {
        try {
            const resp = await fetch('/api/stats');
            if (!resp.ok) return;
            const data = await resp.json();
            document.getElementById('stat-total-incidents').textContent = data.dataset.total_incidents ?? '--';
            document.getElementById('stat-approved').textContent = data.feedback.approved ?? '--';
            document.getElementById('stat-pending').textContent  = data.feedback.pending  ?? '--';
        } catch(err) { console.error('Failed to load stats', err); }
    };

    // ── Feedback Tab ─────────────────────────────────────────────────────────

    window.loadPendingFeedback = async function() {
        const grid = document.getElementById('feedback-list');
        grid.innerHTML = '<div class="loading-text">Loading…</div>';
        try {
            const resp = await fetch('/api/feedback/pending');
            const data = await resp.json();
            document.getElementById('pending-badge').textContent = data.length;
            if (data.length === 0) {
                grid.innerHTML = '<div class="empty-state-small"><i class="fa-solid fa-party-horn"></i> No pending feedback! 🎉</div>';
                return;
            }
            grid.innerHTML = '';
            data.forEach(fb => {
                const card = document.createElement('div');
                card.className = 'glass-card feedback-item';
                card.innerHTML = `
                    <div class="fb-meta">
                        <span class="fb-id">ID: ${fb.id.split('-')[0]}</span>
                        <span class="fb-badge">Needs Review</span>
                    </div>
                    <div class="fb-section"><h4>Symptoms</h4><p>${escapeHtml(fb.original_symptoms)}</p></div>
                    <div class="fb-section"><h4>Proposed Root Cause</h4><p>${escapeHtml(fb.corrected_root_cause || '—')}</p></div>
                    <div class="fb-section"><h4>Proposed Fix</h4><p>${escapeHtml(fb.corrected_fix || '—')}</p></div>
                    <div class="fb-actions">
                        <button class="btn btn-secondary" onclick="rejectFeedback('${fb.id}')">Reject</button>
                        <button class="btn btn-approve" onclick="approveFeedback('${fb.id}')">
                            <i class="fa-solid fa-check"></i> Approve & Ingest
                        </button>
                    </div>
                `;
                grid.appendChild(card);
            });
        } catch {
            grid.innerHTML = '<div style="color:var(--accent-red)">Failed to load feedback queue.</div>';
        }
    };

    window.approveFeedback = async function(id) {
        try {
            const resp = await fetch(`/api/feedback/${id}/approve`, { method: 'POST' });
            if (!resp.ok) throw new Error();
            showToast('Feedback approved and ingested to Qdrant!', 'success');
            loadPendingFeedback();
        } catch {
            showToast('Error approving feedback.', 'error');
        }
    };

    window.rejectFeedback = function() {
        showToast('Feedback rejected (not ingested).', 'info');
        loadPendingFeedback();
    };

    // ── Feedback Actions ─────────────────────────────────────────────────────

    btnThumbUp.addEventListener('click', () => submitFeedback('positive'));
    btnThumbDown.addEventListener('click', () => {
        if (!currentAnalysisId) return;
        modal.classList.remove('hidden');
    });

    const closeModal = () => modal.classList.add('hidden');
    btnCloseModal.addEventListener('click', closeModal);
    btnCancelModal.addEventListener('click', closeModal);

    btnSubmitModal.addEventListener('click', () => {
        const rootCause = document.getElementById('correction-root-cause').value;
        const fix       = document.getElementById('correction-fix').value;
        const notes     = document.getElementById('correction-notes').value;
        if (!rootCause || !fix) { showToast('Please provide both root cause and fix.', 'error'); return; }
        submitFeedback('negative', { corrected_root_cause: rootCause, corrected_fix: fix, user_notes: notes });
        closeModal();
    });

    async function submitFeedback(rating, corrections = {}) {
        btnThumbUp.disabled  = true;
        btnThumbDown.disabled = true;
        if (rating === 'positive') btnThumbUp.classList.add('voted');
        if (rating === 'negative') btnThumbDown.classList.add('voted');

        try {
            await fetch('/api/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    analysis_id: currentAnalysisId,
                    original_symptoms: currentSymptoms,
                    ai_diagnosis: currentDiagnosis,
                    rating,
                    ...corrections,
                }),
            });
            showToast('Feedback submitted. Thank you!', 'success');
            if (rating === 'negative') {
                const data = await (await fetch('/api/stats')).json();
                document.getElementById('pending-badge').textContent = data.feedback.pending;
            }
        } catch {
            showToast('Error saving feedback.', 'error');
            btnThumbUp.disabled  = false;
            btnThumbDown.disabled = false;
        }
    }

    // ── Pricing / Stripe ─────────────────────────────────────────────────────

    document.getElementById('btn-checkout')?.addEventListener('click', async () => {
        const email = document.getElementById('checkout-email').value.trim();
        if (!email) { showToast('Please enter your email first.', 'error'); return; }

        const btn = document.getElementById('btn-checkout');
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Creating session…';

        try {
            const resp = await fetch('/api/billing/checkout', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ user_email: email }),
            });

            if (resp.status === 503) {
                showToast('Stripe not configured on this server yet. Check back soon!', 'info');
                return;
            }

            if (!resp.ok) throw new Error('Checkout failed');
            const data = await resp.json();
            window.location.href = data.checkout_url;
        } catch {
            showToast('Failed to create checkout session.', 'error');
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-brands fa-stripe"></i> Upgrade to Pro — $9/mo';
        }
    });

    // Check for upgrade success redirect param
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('upgrade') === 'success') {
        showToast('🎉 Welcome to Pro! Unlimited analyses unlocked.', 'success');
        window.history.replaceState({}, '', '/');
    }

    // ── Utilities ─────────────────────────────────────────────────────────────

    function escapeHtml(str) {
        if (!str) return '';
        return str
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    window.loadPendingBadge = async function() {
        try {
            const resp = await fetch('/api/stats');
            const data = await resp.json();
            document.getElementById('pending-badge').textContent = data.feedback.pending;
        } catch {}
    };

    function showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        const icons = { success: 'fa-circle-check', error: 'fa-circle-exclamation', info: 'fa-circle-info' };
        toast.innerHTML = `
            <i class="fa-solid ${icons[type] || icons.info}"></i>
            <span class="toast-message">${escapeHtml(message)}</span>
        `;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.animation = 'toastFadeOut 0.35s ease forwards';
            setTimeout(() => toast.remove(), 350);
        }, 3500);
    }

    // ── Init ─────────────────────────────────────────────────────────────────
    applySettingsToUI();
    loadPendingBadge();
    loadBillingStatus();
});

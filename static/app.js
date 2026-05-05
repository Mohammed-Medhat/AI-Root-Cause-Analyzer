document.addEventListener('DOMContentLoaded', () => {
    // State
    let currentAnalysisId = null;
    let currentSymptoms = "";
    let currentDiagnosis = "";

    // DOM Elements
    const navItems = document.querySelectorAll('.nav-item');
    const sections = document.querySelectorAll('.view-section');
    const pageTitle = document.getElementById('page-title');
    
    // Analyzer Elements
    const analyzeBtn = document.getElementById('analyze-btn');
    const symptomsInput = document.getElementById('symptoms-input');
    const loadingState = document.getElementById('loading-state');
    const resultsContainer = document.getElementById('results-container');
    const diagnosisText = document.getElementById('diagnosis-text');
    
    // Feedback Elements
    const btnThumbUp = document.getElementById('btn-thumb-up');
    const btnThumbDown = document.getElementById('btn-thumb-down');
    
    // Modal Elements
    const modal = document.getElementById('correction-modal');
    const btnCloseModal = document.getElementById('close-modal');
    const btnCancelModal = document.getElementById('btn-cancel-correction');
    const btnSubmitModal = document.getElementById('btn-submit-correction');

    // Navigation Logic
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            // Update active state
            navItems.forEach(n => n.classList.remove('active'));
            item.classList.add('active');

            // Show section
            const tabId = item.getAttribute('data-tab');
            sections.forEach(s => s.classList.add('hidden'));
            document.getElementById(tabId).classList.remove('hidden');

            // Update title
            const titleMap = {
                'analyzer': 'Root Cause Analyzer',
                'feedback': 'Feedback Review Queue',
                'stats': 'System Telemetry'
            };
            pageTitle.textContent = titleMap[tabId];

            // Load specific data if needed
            if (tabId === 'stats') loadStats();
            if (tabId === 'feedback') loadPendingFeedback();
        });
    });

    // Analyze Incident
    analyzeBtn.addEventListener('click', async () => {
        const symptoms = symptomsInput.value.trim();
        if (!symptoms) {
            showToast('Please enter incident symptoms.', 'error');
            return;
        }

        // UI updates
        analyzeBtn.disabled = true;
        resultsContainer.classList.add('hidden');
        loadingState.classList.remove('hidden');
        
        currentSymptoms = symptoms;

        try {
            const response = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ symptoms })
            });

            if (!response.ok) throw new Error('Analysis failed');

            const data = await response.json();
            currentAnalysisId = data.analysis_id;
            currentDiagnosis = data.diagnosis;

            // Render Markdown
            diagnosisText.innerHTML = marked.parse(currentDiagnosis);
            
            // Reset feedback buttons
            btnThumbUp.classList.remove('text-green');
            btnThumbDown.classList.remove('text-red');
            btnThumbUp.disabled = false;
            btnThumbDown.disabled = false;

            loadingState.classList.add('hidden');
            resultsContainer.classList.remove('hidden');
            showToast('Analysis complete', 'success');

        } catch (error) {
            console.error(error);
            loadingState.classList.add('hidden');
            showToast('Error connecting to analyzer backend.', 'error');
        } finally {
            analyzeBtn.disabled = false;
        }
    });

    // Feedback Actions
    btnThumbUp.addEventListener('click', () => submitFeedback('positive'));
    btnThumbDown.addEventListener('click', () => {
        modal.classList.remove('hidden');
    });

    // Modal Actions
    const closeModal = () => modal.classList.add('hidden');
    btnCloseModal.addEventListener('click', closeModal);
    btnCancelModal.addEventListener('click', closeModal);

    btnSubmitModal.addEventListener('click', () => {
        const rootCause = document.getElementById('correction-root-cause').value;
        const fix = document.getElementById('correction-fix').value;
        const notes = document.getElementById('correction-notes').value;

        if (!rootCause || !fix) {
            showToast('Please provide both root cause and fix.', 'error');
            return;
        }

        submitFeedback('negative', {
            corrected_root_cause: rootCause,
            corrected_fix: fix,
            user_notes: notes
        });

        closeModal();
    });

    async function submitFeedback(rating, corrections = {}) {
        btnThumbUp.disabled = true;
        btnThumbDown.disabled = true;

        if(rating === 'positive') btnThumbUp.style.color = 'var(--accent-green)';
        if(rating === 'negative') btnThumbDown.style.color = 'var(--accent-red)';

        try {
            const payload = {
                analysis_id: currentAnalysisId,
                original_symptoms: currentSymptoms,
                ai_diagnosis: currentDiagnosis,
                rating: rating,
                ...corrections
            };

            const response = await fetch('/api/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!response.ok) throw new Error('Feedback submission failed');
            
            showToast('Feedback submitted successfully. Thank you!', 'success');
            
            // Auto update pending badge if negative
            if(rating === 'negative') loadPendingBadge();
            
        } catch (error) {
            console.error(error);
            showToast('Error saving feedback.', 'error');
            btnThumbUp.disabled = false;
            btnThumbDown.disabled = false;
        }
    }

    // Load Stats
    window.loadStats = async function() {
        try {
            const response = await fetch('/api/stats');
            if(!response.ok) return;
            const data = await response.json();
            
            document.getElementById('stat-total-incidents').textContent = data.dataset.total_incidents;
            document.getElementById('stat-approved').textContent = data.feedback.approved;
            document.getElementById('stat-pending').textContent = data.feedback.pending;
            
        } catch(err) {
            console.error('Failed to load stats', err);
        }
    };

    // Load Pending Feedback
    window.loadPendingFeedback = async function() {
        const grid = document.getElementById('feedback-list');
        grid.innerHTML = '<div style="color:var(--text-muted)">Loading pending feedback...</div>';

        try {
            const response = await fetch('/api/feedback/pending');
            const data = await response.json();
            
            document.getElementById('pending-badge').textContent = data.length;

            if(data.length === 0) {
                grid.innerHTML = '<div style="color:var(--text-muted)">No pending feedback to review! 🎉</div>';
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
                    
                    <div class="fb-section">
                        <h4>Symptoms</h4>
                        <p>${fb.original_symptoms}</p>
                    </div>

                    <div class="fb-section">
                        <h4>Proposed Correction (Root Cause)</h4>
                        <p>${fb.corrected_root_cause}</p>
                    </div>
                    
                    <div class="fb-section">
                        <h4>Proposed Fix</h4>
                        <p>${fb.corrected_fix}</p>
                    </div>

                    <div class="fb-actions">
                        <button class="btn btn-secondary" onclick="rejectFeedback('${fb.id}')">Reject</button>
                        <button class="btn btn-approve" onclick="approveFeedback('${fb.id}')">
                            <i class="fa-solid fa-check"></i> Approve & Ingest
                        </button>
                    </div>
                `;
                grid.appendChild(card);
            });
        } catch(err) {
            grid.innerHTML = '<div style="color:var(--accent-red)">Failed to load feedback queue.</div>';
        }
    };

    window.loadPendingBadge = async function() {
        try {
            const response = await fetch('/api/stats');
            const data = await response.json();
            document.getElementById('pending-badge').textContent = data.feedback.pending;
        } catch(e){}
    }

    // Approve feedback globally
    window.approveFeedback = async function(id) {
        try {
            const response = await fetch(`/api/feedback/${id}/approve`, { method: 'POST' });
            if(!response.ok) throw new Error();
            showToast('Feedback approved and ingested to ChromaDB!', 'success');
            loadPendingFeedback();
        } catch(err) {
            showToast('Error approving feedback.', 'error');
        }
    }

    // Reject feedback (mock functionality)
    window.rejectFeedback = function(id) {
        showToast('Feedback rejected (not ingested).', 'info');
        loadPendingFeedback(); // Normally we'd send a DELETE to backend
    }

    // Toast Utility
    function showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        
        let icon = 'fa-circle-info';
        if(type === 'success') icon = 'fa-circle-check';
        if(type === 'error') icon = 'fa-circle-exclamation';

        toast.innerHTML = `
            <i class="fa-solid ${icon} ${type}"></i>
            <span class="toast-message">${message}</span>
        `;
        
        container.appendChild(toast);
        
        setTimeout(() => {
            toast.style.animation = 'fadeOut 0.3s ease forwards';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // Init
    loadPendingBadge();
});

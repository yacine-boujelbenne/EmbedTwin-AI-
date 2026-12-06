// EmbedTwin AI Dashboard JavaScript

document.addEventListener('DOMContentLoaded', function() {
    // Auto-refresh stats every 30 seconds on overview page
    if (window.location.pathname === '/') {
        setInterval(fetchStats, 30000);
    }
});

async function fetchStats() {
    try {
        const response = await fetch('/api/stats');
        const stats = await response.json();
        // Update stat cards
        document.querySelectorAll('.stat-value').forEach((el, index) => {
            const keys = ['models', 'approved_models', 'simulation_runs', 'verification_runs', 'failed_verifications', 'approved_releases'];
            if (keys[index]) {
                el.textContent = stats[keys[index]] || 0;
            }
        });
    } catch (e) {
        console.warn('Failed to fetch stats:', e);
    }
}
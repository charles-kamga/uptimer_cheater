// UpTimer Config Generator - Frontend Logic

const SCHEDULE_PRESETS = {
    "": "Continu (toutes les 30 min)",
    "every 2 days": "Tous les 2 jours",
    "every 3 days": "Tous les 3 jours",
    "every 5 days": "Tous les 5 jours",
    "daily": "Quotidien",
    "weekly": "Hebdomadaire",
    "monthly": "Mensuel",
};

const SCHEDULE_TO_CRON = {
    "": "*/30 * * * *",
    "every 2 days": "0 6 */2 * *",
    "every 3 days": "0 6 */3 * *",
    "every 5 days": "0 6 */5 * *",
    "daily": "0 6 * * *",
    "weekly": "0 6 * * 0",
    "monthly": "0 6 1 * *",
};

let targets = [];

// DOM Elements
const urlInput = document.getElementById('urlInput');
const nameInput = document.getElementById('nameInput');
const typeSelect = document.getElementById('typeSelect');
const scheduleSelect = document.getElementById('scheduleSelect');
const targetsList = document.getElementById('targetsList');
const targetCount = document.getElementById('targetCount');
const outputConfig = document.getElementById('outputConfig');
const outputRender = document.getElementById('outputRender');
const outputEnv = document.getElementById('outputEnv');

// Initialize
updateOutputs();

// Add target
function addTarget() {
    const url = urlInput.value.trim();
    if (!url) {
        alert('Merci d\'entrer une URL');
        return;
    }

    // Validate URL
    try {
        new URL(url);
    } catch {
        alert('URL invalide');
        return;
    }

    const name = nameInput.value.trim() || generateNameFromUrl(url);
    const type = typeSelect.value;
    const schedule = scheduleSelect.value;

    // Check duplicate
    if (targets.some(t => t.url === url || t.name === name)) {
        alert('Cette cible existe déjà (URL ou nom)');
        return;
    }

    targets.push({ name, url, type, schedule });
    saveAndRender();
    clearForm();
}

// Generate name from URL
function generateNameFromUrl(url) {
    try {
        const parsed = new URL(url);
        return parsed.hostname.replace('www.', '').replace(/\./g, '-');
    } catch {
        return 'target';
    }
}

// Clear form
function clearForm() {
    urlInput.value = '';
    nameInput.value = '';
    typeSelect.value = 'https';
    scheduleSelect.value = '';
}

// Remove target
function removeTarget(index) {
    targets.splice(index, 1);
    saveAndRender();
}

// Save to localStorage and re-render
function saveAndRender() {
    localStorage.setItem('uptimer-targets', JSON.stringify(targets));
    renderTargets();
    updateOutputs();
}

// Render targets list
function renderTargets() {
    targetCount.textContent = targets.length;

    if (targets.length === 0) {
        targetsList.innerHTML = '<div class="empty-state">Aucune cible pour l\'instant. Ajoute ta première URL ci-dessus.</div>';
        return;
    }

    targetsList.innerHTML = targets.map((t, i) => `
        <div class="target-item">
            <div class="target-info">
                <div class="target-name">${escapeHtml(t.name)}</div>
                <div class="target-meta">${escapeHtml(t.url)} • ${t.type.toUpperCase()}</div>
            </div>
            <div>
                <span class="schedule-badge ${t.schedule ? '' : 'continuous'}">
                    ${SCHEDULE_PRESETS[t.schedule] || 'Continu'}
                </span>
                <button class="btn-danger" style="margin-left: 8px; padding: 4px 10px; font-size: 12px;" onclick="removeTarget(${i})">Supprimer</button>
            </div>
        </div>
    `).join('');
}

// Load from localStorage on startup
function loadStoredTargets() {
    const stored = localStorage.getItem('uptimer-targets');
    if (stored) {
        try {
            targets = JSON.parse(stored);
        } catch {
            targets = [];
        }
    }
    renderTargets();
    updateOutputs();
}

// Load config.yaml file
function loadConfig() {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.yaml,.yml';
    input.onchange = (e) => {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (evt) => {
            try {
                parseYamlConfig(evt.target.result);
                saveAndRender();
                alert('Config chargée avec succès !');
            } catch (err) {
                alert('Erreur de parsing YAML: ' + err.message);
            }
        };
        reader.readAsText(file);
    };
    input.click();
}

// Parse YAML config (simple parser for our structure)
function parseYamlConfig(yamlText) {
    // Simple regex-based parsing for our specific structure
    const targetMatches = yamlText.matchAll(/- name:\s*"?([^"\n]+)"?\s*\n\s*url:\s*"?([^"\n]+)"?\s*\n\s*check_type:\s*"?([^"\n]+)"?/g);
    targets = [];
    for (const match of targetMatches) {
        const [, name, url, check_type] = match;
        // Try to find schedule
        const scheduleMatch = yamlText.match(new RegExp(`name:\\s*"?${name.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\$&')}"?[\\s\\S]*?schedule:\\s*"?([^"\\n]+)"?`));
        targets.push({
            name: name.trim(),
            url: url.trim(),
            type: check_type.trim(),
            schedule: scheduleMatch ? scheduleMatch[1].trim() : ''
        });
    }
}

// Update all outputs
function updateOutputs() {
    outputConfig.textContent = generateConfigYaml();
    outputRender.textContent = generateRenderYaml();
    outputEnv.textContent = generateEnvExample();
}

// Generate config.yaml
function generateConfigYaml() {
    let yaml = '# UpTimer Configuration\n# Generated by UpTimer Config Generator\n\ntargets:\n';
    if (targets.length === 0) {
        yaml += '  # No targets configured\n';
    } else {
        for (const t of targets) {
            yaml += `  - name: "${t.name}"\n`;
            yaml += `    url: "${t.url}"\n`;
            yaml += `    check_type: "${t.type}"\n`;
            yaml += `    timeout_seconds: 10\n`;
            if (t.schedule) {
                yaml += `    schedule: "${t.schedule}"\n`;
            }
            yaml += '\n';
        }
    }
    yaml += `telegram:\n  bot_token: "YOUR_BOT_TOKEN_HERE"\n  chat_id: "YOUR_CHAT_ID_HERE"\n  parse_mode: "HTML"\n  disable_web_page_preview: true\n\n`;
    yaml += `storage:\n  type: "sqlite"\n  path: "data/uptimer.db"\n  retention_days: 30\n\n`;
    yaml += `check_interval_seconds: 60\nmax_concurrent_checks: 10\nlog_level: "INFO"\n`;
    return yaml;
}

// Generate render.yaml
function generateRenderYaml() {
    // Collect unique schedules
    const schedules = [...new Set(targets.map(t => t.schedule).filter(Boolean))];
    const hasContinuous = targets.some(t => !t.schedule);

    let yaml = `# Render Cron Job configuration for UpTimer\n# Generated by UpTimer Config Generator\n# Deploy with: render deploy --config render.yaml\n\nservices:\n`;

    // Continuous (frequent) job
    if (hasContinuous) {
        yaml += `  # Frequent checks (targets with no schedule)\n`;
        yaml += `  - type: cron\n`;
        yaml += `    name: uptimer-frequent\n`;
        yaml += `    runtime: python3\n`;
        yaml += `    buildCommand: |\n`;
        yaml += `      pip install -r requirements.txt\n`;
        yaml += `    startCommand: python -m uptimer -c config.yaml once --schedule "continuous"\n`;
        yaml += `    schedule: "*/30 * * * *"\n`;
        yaml += `    envVars:\n`;
        yaml += `      - key: PYTHON_VERSION\n`;
        yaml += `        value: 3.11.0\n`;
        yaml += `      - key: TELEGRAM_BOT_TOKEN\n`;
        yaml += `        sync: false\n`;
        yaml += `      - key: TELEGRAM_CHAT_ID\n`;
        yaml += `        sync: false\n`;
        yaml += `    disk:\n`;
        yaml += `      name: uptimer-data\n`;
        yaml += `      mountPath: /opt/render/project/src/data\n`;
        yaml += `      sizeGB: 1\n\n`;
    }

    // Scheduled jobs
    const scheduleOrder = ['daily', 'every 2 days', 'every 3 days', 'every 5 days', 'weekly', 'monthly'];
    const orderedSchedules = scheduleOrder.filter(s => schedules.includes(s));

    for (const schedule of orderedSchedules) {
        const cron = SCHEDULE_TO_CRON[schedule];
        const name = schedule.replace(/ /g, '-');
        const displayName = SCHEDULE_PRESETS[schedule];

        yaml += `  # ${displayName}\n`;
        yaml += `  - type: cron\n`;
        yaml += `    name: uptimer-${name}\n`;
        yaml += `    runtime: python3\n`;
        yaml += `    buildCommand: pip install -r requirements.txt\n`;
        yaml += `    startCommand: python -m uptimer -c config.yaml once --schedule "${schedule}"\n`;
        yaml += `    schedule: "${cron}"\n`;
        yaml += `    envVars:\n`;
        yaml += `      - key: PYTHON_VERSION\n`;
        yaml += `        value: 3.11.0\n`;
        yaml += `      - key: TELEGRAM_BOT_TOKEN\n`;
        yaml += `        sync: false\n`;
        yaml += `      - key: TELEGRAM_CHAT_ID\n`;
        yaml += `        sync: false\n`;
        yaml += `    disk:\n`;
        yaml += `      name: uptimer-data\n`;
        yaml += `      mountPath: /opt/render/project/src/data\n`;
        yaml += `      sizeGB: 1\n\n`;
    }

    return yaml.trim() + '\n';
}

// Generate env example
function generateEnvExample() {
    return `# Environment Variables for Render
# Add these in each Cron Job's Environment Variables section

TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_CHAT_ID=your_chat_id_from_userinfobot

# Optional: override defaults
# PYTHON_VERSION=3.11.0
# LOG_LEVEL=INFO
`;
}

// Show tab
function showTab(tab) {
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.output-content').forEach(el => el.style.display = 'none');

    event.target.classList.add('active');
    document.getElementById(`output${tab.charAt(0).toUpperCase() + tab.slice(1)}`).style.display = 'block';
}

// Download config.yaml
function downloadConfig() {
    downloadFile('config.yaml', generateConfigYaml());
}

// Download render.yaml
function downloadRender() {
    downloadFile('render.yaml', generateRenderYaml());
}

// Download helper
function downloadFile(filename, content) {
    const blob = new Blob([content], { type: 'text/yaml' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

// Escape HTML
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Load stored targets on startup
loadStoredTargets();
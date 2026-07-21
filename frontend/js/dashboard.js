// ============================================================
// FUNCȚII PENTRU DASHBOARD - CORECTATE
// ============================================================

let lastGeneratedQuestions = [];
let currentQuestion = null;
let currentQuestionIndex = -1;
let codeRunAttempts = 0;
let lastScore = 0;
const MAX_ATTEMPTS_BEFORE_SOLUTION = 3;

// ============================================================
// RULEAZĂ COD ÎN EDITOR
// ============================================================
async function ruleazaCod() {
    const code = document.getElementById('code-editor').value;
    const stdin = document.getElementById('stdin-input').value;
    const outputElement = document.getElementById('output');

    if (!code.trim()) {
        outputElement.textContent = '⚠️ Te rugăm să scrii cod înainte de a rula!';
        return;
    }

    outputElement.textContent = '⏳ Se rulează codul...';

    try {
        const headers = { 'Content-Type': 'application/json' };
        const token = localStorage.getItem('accessToken');
        if (token) headers['Authorization'] = `Bearer ${token}`;

        // 🔥 CORECT: folosește calea relativă, nu window.location.origin
        const response = await fetch('/compile', {
            method: 'POST',
            headers: headers,
            body: JSON.stringify({ code, language: 'cpp', stdin })
        });

        const result = await response.json();
        if (!response.ok) {
            outputElement.textContent = `❌ Eroare server: ${result.detail || JSON.stringify(result)}`;
            return;
        }

        let text = `✅ Exit code: ${result.exit_code || 0}\n`;
        if (result.output) {
            text += `\n📤 Output:\n${result.output}`;
        }
        if (result.error) {
            text += `\n❌ Eroare:\n${result.error}`;
        }
        outputElement.textContent = text.trim();
    } catch (error) {
        outputElement.textContent = '❌ Eroare la rulare: ' + error.message;
    }
}

// ============================================================
// GENEREAZĂ MEETING
// ============================================================
async function genereazaMeeting() {
    const subject = document.getElementById('meeting-subject').value.trim() || 'BacInfo';
    const outputElement = document.getElementById('meeting-output');
    
    outputElement.textContent = '⏳ Se generează linkul...';

    try {
        const headers = { 'Content-Type': 'application/json' };
        const token = localStorage.getItem('accessToken');
        if (token) headers['Authorization'] = `Bearer ${token}`;

        // 🔥 CORECT: folosește calea relativă
        const response = await fetch('/generate-meeting', {
            method: 'POST',
            headers: headers,
            body: JSON.stringify({ nume_materie: subject })
        });

        const result = await response.json();
        if (!response.ok) {
            outputElement.textContent = `❌ Eroare server: ${result.detail || JSON.stringify(result)}`;
            return;
        }

        outputElement.innerHTML = `
            <strong>✅ Link întâlnire:</strong> 
            <a href="${result.link_intalnire}" target="_blank" rel="noreferrer">${result.link_intalnire}</a>
            <br>
            <small style="color: var(--text-secondary);">Camera: ${result.nume_camera || 'N/A'}</small>
            <br>
            <button class="btn btn-outline btn-sm" onclick="navigator.clipboard.writeText('${result.link_intalnire}')" style="margin-top:0.5rem;">
                <i class="fas fa-copy"></i> Copiază link
            </button>
        `;
    } catch (error) {
        outputElement.textContent = '❌ Eroare la generare: ' + error.message;
    }
}

// ============================================================
// GENEREAZĂ TEST - VERSIUNE ÎMBUNĂTĂȚITĂ
// ============================================================
async function genereazaTest() {
    const category = document.getElementById('test-category').value.trim();
    const count = Number(document.getElementById('test-count').value) || 5;
    const minDifficulty = Number(document.getElementById('test-min-difficulty').value) || 1;
    const maxDifficulty = Number(document.getElementById('test-max-difficulty').value) || 10;
    const outputElement = document.getElementById('test-output');
    const listContainer = document.getElementById('test-questions-list');

    outputElement.textContent = '⏳ Se generează testul...';

    try {
        const headers = { 'Content-Type': 'application/json' };
        const token = localStorage.getItem('accessToken');
        if (token) headers['Authorization'] = `Bearer ${token}`;

        // 🔥 CORECT: folosește calea relativă
        const response = await fetch('/generate-test', {
            method: 'POST',
            headers: headers,
            body: JSON.stringify({ 
                category, 
                count, 
                min_difficulty: minDifficulty, 
                max_difficulty: maxDifficulty,
                exercise_types: ['grila', 'cod', 'scris'],
                randomize: true
            })
        });

        const result = await response.json();
        if (!response.ok) {
            outputElement.textContent = `❌ Eroare server: ${result.detail || JSON.stringify(result)}`;
            return;
        }

        const questions = result.questions || [];
        if (!questions.length) {
            outputElement.textContent = '⚠️ Nu s-au generat întrebări. Încearcă alte criterii.';
            if (listContainer) listContainer.innerHTML = '<p style="color: var(--text-secondary);">Nu există întrebări pentru criteriile selectate.</p>';
            return;
        }

        // Salvează întrebările pentru navigare
        lastGeneratedQuestions = questions;
        currentQuestionIndex = -1;
        
        // Afișează lista de întrebări
        if (listContainer) {
            const items = questions.map((item, index) => {
                const type = item.exercise_type || item.tip || 'scris';
                const difficulty = item.difficulty || '?';
                const questionText = item.question || item.text || 'Fără enunț';
                return `${index + 1}. [${type.toUpperCase()}] [Dificultate ${difficulty}] ${questionText.substring(0, 80)}${questionText.length > 80 ? '...' : ''}`;
            });
            listContainer.innerHTML = items.join('<br>');
        }

        // Încarcă prima întrebare
        if (questions.length > 0) {
            loadQuestion(0);
        }

        outputElement.textContent = `✅ Test generat cu succes! ${questions.length} întrebări.`;

    } catch (error) {
        outputElement.textContent = '❌ Eroare la generare: ' + error.message;
    }
}

// ============================================================
// ÎNCARCĂ O ÎNTREBARE SPECIFICĂ
// ============================================================
function loadQuestion(index) {
    if (!lastGeneratedQuestions.length || index < 0 || index >= lastGeneratedQuestions.length) {
        return;
    }

    const q = lastGeneratedQuestions[index];
    currentQuestion = q;
    currentQuestionIndex = index;
    codeRunAttempts = 0;
    lastScore = 0;

    // Actualizează UI-ul cu întrebarea curentă
    const promptContainer = document.getElementById('current-question-prompt');
    const hintContainer = document.getElementById('current-question-hint');
    const solutionContainer = document.getElementById('current-question-solution');
    const typeContainer = document.getElementById('current-question-type');
    const counterContainer = document.getElementById('current-question-counter');

    if (promptContainer) {
        promptContainer.textContent = q.question || q.text || 'Fără enunț';
    }
    if (hintContainer) {
        hintContainer.textContent = q.hint || q.cerinte || 'Nu există hint pentru acest exercițiu.';
    }
    if (solutionContainer) {
        solutionContainer.textContent = '🔒 Soluția este ascunsă. Rezolvă exercițiul pentru a o vedea.';
        solutionContainer.style.color = 'var(--text-secondary)';
    }
    if (typeContainer) {
        const type = q.exercise_type || q.tip || 'scris';
        typeContainer.textContent = `📋 Tip: ${type.toUpperCase()}`;
    }
    if (counterContainer) {
        counterContainer.textContent = `Întrebarea ${index + 1} din ${lastGeneratedQuestions.length}`;
    }

    // Afișează secțiunea corespunzătoare
    showAnswerSection(q);
}

// ============================================================
// AFIȘEAZĂ SECȚIUNEA DE RĂSPUNS CORESPUNZĂTOARE
// ============================================================
function showAnswerSection(q) {
    const type = (q.exercise_type || q.tip || '').toLowerCase();
    
    const codeSection = document.getElementById('code-answer-section');
    const grilaSection = document.getElementById('grila-answer-section');
    const writtenSection = document.getElementById('written-answer-section');
    const resultElement = document.getElementById('question-result');

    // Ascunde toate secțiunile
    if (codeSection) codeSection.style.display = 'none';
    if (grilaSection) grilaSection.style.display = 'none';
    if (writtenSection) writtenSection.style.display = 'none';
    
    // Curăță rezultatul anterior
    if (resultElement) {
        resultElement.textContent = '';
        resultElement.className = 'feedback-box';
    }

    if (type === 'cod') {
        if (codeSection) {
            codeSection.style.display = 'block';
            const editor = document.getElementById('test-code-editor');
            if (editor) editor.value = '';
        }
    } else if (type === 'grila') {
        if (grilaSection) {
            grilaSection.style.display = 'block';
            renderGrilaOptions(q.options || q.optiuni || []);
        }
    } else if (type === 'scris') {
        if (writtenSection) {
            writtenSection.style.display = 'block';
            const writtenInput = document.getElementById('test-written-answer');
            if (writtenInput) writtenInput.value = '';
        }
    }
}

// ============================================================
// RENDER OPȚIUNI GRILĂ
// ============================================================
function renderGrilaOptions(options) {
    const optionsContainer = document.getElementById('grila-options');
    if (!optionsContainer) return;
    
    if (!options || !options.length) {
        optionsContainer.innerHTML = '<p style="color: var(--text-secondary);">Nu există opțiuni disponibile.</p>';
        return;
    }
    
    // Dacă opțiunile sunt în formatul "A) text", le extragem
    const cleanOptions = options.map(opt => {
        if (typeof opt === 'string' && opt.match(/^[A-D]\)/)) {
            return opt;
        }
        return opt;
    });
    
    optionsContainer.innerHTML = cleanOptions.map((option, index) => {
        const letter = String.fromCharCode(65 + index);
        return `
            <label class="option-item">
                <input type="radio" name="grila-answer" value="${option}">
                <span>${option}</span>
            </label>
        `;
    }).join('');
}

// ============================================================
// TRIMITE SOLUȚIA
// ============================================================
async function submitSolution() {
    if (!currentQuestion) {
        showFeedback('⚠️ Nu există un exercițiu activ. Generează un test mai întâi.');
        return;
    }

    const type = (currentQuestion.exercise_type || currentQuestion.tip || '').toLowerCase();
    const resultElement = document.getElementById('question-result');

    if (type === 'cod') {
        const code = document.getElementById('test-code-editor').value;
        if (!code.trim()) {
            showFeedback('⚠️ Scrie soluția în editor înainte să trimiți.');
            return;
        }
        resultElement.textContent = '⏳ Se verifică soluția C++...';
        await evaluateCodeSubmission(code, resultElement, true);
    } else if (type === 'grila') {
        const selected = document.querySelector('input[name="grila-answer"]:checked');
        if (!selected) {
            showFeedback('⚠️ Alege o variantă înainte să trimiți.');
            return;
        }
        evaluateGrilaSubmission(selected.value, resultElement);
    } else if (type === 'scris') {
        const answer = document.getElementById('test-written-answer').value;
        if (!answer.trim()) {
            showFeedback('⚠️ Scrie un răspuns înainte să trimiți.');
            return;
        }
        evaluateWrittenSubmission(answer, resultElement);
    } else {
        showFeedback('⚠️ Tip de exercițiu necunoscut.');
    }
}

// ============================================================
// EVALUEAZĂ COD
// ============================================================
async function evaluateCodeSubmission(code, outputElement, advanceOnSuccess = false) {
    try {
        const headers = { 'Content-Type': 'application/json' };
        const token = localStorage.getItem('accessToken');
        if (token) headers['Authorization'] = `Bearer ${token}`;

        // 🔥 CORECT: folosește calea relativă
        const response = await fetch('/compile', {
            method: 'POST',
            headers: headers,
            body: JSON.stringify({ code, language: 'cpp' })
        });

        const result = await response.json();
        if (!response.ok) {
            outputElement.textContent = `❌ Eroare server: ${result.detail || JSON.stringify(result)}`;
            return;
        }

        let text = `✅ Exit code: ${result.exit_code || 0}`;
        if (result.output) {
            text += `\n\n📤 Output:\n${result.output}`;
        }
        if (result.error) {
            text += `\n\n❌ Eroare:\n${result.error}`;
        }
        outputElement.textContent = text;

        const success = result.exit_code === 0 && !result.error;
        lastScore = success ? 100 : 0;
        updateCodeScoreDisplay(lastScore);

        if (success) {
            showFeedback('✅ Soluția este corectă!');
            outputElement.className = 'feedback-box correct';
            
            // Afișează soluția
            showSolution();
            
            if (advanceOnSuccess) {
                setTimeout(() => {
                    if (currentQuestionIndex < lastGeneratedQuestions.length - 1) {
                        loadQuestion(currentQuestionIndex + 1);
                        outputElement.textContent = '📋 Următorul exercițiu a fost încărcat.';
                        outputElement.className = 'feedback-box info';
                    } else {
                        outputElement.textContent += '\n\n🎉 Ai terminat toate exercițiile!';
                        outputElement.className = 'feedback-box correct';
                    }
                }, 2000);
            }
        } else {
            codeRunAttempts += 1;
            outputElement.className = 'feedback-box wrong';
            
            if (codeRunAttempts >= MAX_ATTEMPTS_BEFORE_SOLUTION && currentQuestion.solution_code) {
                showSolution();
                showFeedback('💡 Ai depășit numărul de încercări. Iată soluția corectă.');
            } else {
                const remaining = MAX_ATTEMPTS_BEFORE_SOLUTION - codeRunAttempts;
                showFeedback(`❌ Soluția nu este corectă. Mai ai ${remaining} încercări înainte de a vedea soluția.`);
            }
        }
    } catch (error) {
        outputElement.textContent = '❌ Eroare la rulare: ' + error.message;
        outputElement.className = 'feedback-box wrong';
    }
}

// ============================================================
// EVALUEAZĂ GRILĂ
// ============================================================
function evaluateGrilaSubmission(answer, outputElement) {
    const expected = currentQuestion.answer || currentQuestion.barem || '';
    const success = answer.trim() === expected.trim();
    lastScore = success ? 100 : 0;
    updateCodeScoreDisplay(lastScore);
    
    if (success) {
        outputElement.textContent = '✅ Răspuns corect!';
        outputElement.className = 'feedback-box correct';
        showFeedback('🎉 Felicitări! Treci la următorul exercițiu.');
        showSolution();
        setTimeout(() => {
            if (currentQuestionIndex < lastGeneratedQuestions.length - 1) {
                loadQuestion(currentQuestionIndex + 1);
            }
        }, 1500);
    } else {
        outputElement.textContent = `❌ Răspuns greșit. Varianta corectă este: ${expected}`;
        outputElement.className = 'feedback-box wrong';
        showFeedback('📖 Încearcă să recitești întrebarea și să trimiți din nou.');
    }
}

// ============================================================
// EVALUEAZĂ SCRIS
// ============================================================
function evaluateWrittenSubmission(answer, outputElement) {
    const normalizedAnswer = normalizeText(answer);
    const expected = normalizeText(currentQuestion.answer || currentQuestion.barem || '');
    const success = expected && normalizedAnswer === expected;
    lastScore = success ? 100 : 0;
    updateCodeScoreDisplay(lastScore);
    
    if (success) {
        outputElement.textContent = '✅ Răspuns corect!';
        outputElement.className = 'feedback-box correct';
        showFeedback('🎉 Felicitări! Treci la următorul exercițiu.');
        showSolution();
        setTimeout(() => {
            if (currentQuestionIndex < lastGeneratedQuestions.length - 1) {
                loadQuestion(currentQuestionIndex + 1);
            }
        }, 1500);
    } else {
        outputElement.textContent = '❌ Răspuns greșit. Încearcă din nou sau folosește hint-ul.';
        outputElement.className = 'feedback-box wrong';
        showFeedback('💡 Folosește hint-ul pentru a găsi răspunsul corect.');
    }
}

// ============================================================
// AFIȘEAZĂ SOLUȚIA CORECTĂ
// ============================================================
function showSolution() {
    const solutionContainer = document.getElementById('current-question-solution');
    if (!solutionContainer) return;
    
    const solution = currentQuestion.solution_code || currentQuestion.barem || currentQuestion.answer || '';
    if (solution) {
        solutionContainer.textContent = `✅ Soluție corectă:\n${solution}`;
        solutionContainer.style.color = 'var(--success)';
    } else {
        solutionContainer.textContent = '📝 Nu există o soluție standard pentru acest exercițiu.';
        solutionContainer.style.color = 'var(--text-secondary)';
    }
}

// ============================================================
// HELPER FUNCTIONS
// ============================================================
function showFeedback(message) {
    const feedback = document.getElementById('solution-feedback');
    if (feedback) {
        feedback.textContent = message;
        feedback.style.display = 'block';
    }
}

function updateCodeScoreDisplay(score) {
    const scoreContainer = document.getElementById('code-score');
    if (scoreContainer) {
        scoreContainer.textContent = `🎯 Punctaj: ${score} / 100`;
    }
}

function normalizeText(text) {
    return text.trim().toLowerCase().replace(/\s+/g, ' ').replace(/[^a-z0-9 ]/g, '');
}

// ============================================================
// BUTON PENTRU URMĂTOAREA ÎNTREBARE
// ============================================================
function nextQuestion() {
    if (currentQuestionIndex < lastGeneratedQuestions.length - 1) {
        loadQuestion(currentQuestionIndex + 1);
        const resultElement = document.getElementById('question-result');
        if (resultElement) {
            resultElement.textContent = '';
            resultElement.className = 'feedback-box';
        }
    } else {
        showFeedback('🎉 Ai terminat toate întrebările din test!');
    }
}
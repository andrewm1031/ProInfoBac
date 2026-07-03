// ============================================================
// TESTS.JS - VERSIUNE CORECTATĂ
// ============================================================

let lastGeneratedQuestions = [];
let currentQuestion = null;
let currentQuestionIndex = -1;
let codeRunAttempts = 0;
let lastScore = 0;
const MAX_ATTEMPTS_BEFORE_SOLUTION = 3;
const SCORE_THRESHOLD = 70;

// ============================================================
// GENEREAZĂ TEST - CU AUTENTIFICARE
// ============================================================
async function genereazaTest() {
    const category = document.getElementById('test-category').value.trim();
    const count = Number(document.getElementById('test-count').value) || 5;
    const minDifficulty = Number(document.getElementById('test-min-difficulty').value) || 1;
    const maxDifficulty = Number(document.getElementById('test-max-difficulty').value) || 10;
    const role = document.getElementById('test-role').value;
    const types = Array.from(document.querySelectorAll('input[name="test-type"]:checked')).map(el => el.value);
    const outputElement = document.getElementById('test-output');

    const token = localStorage.getItem('accessToken');

    if (!token) {
        outputElement.textContent = 'ℹ️ Generare ca guest — progresul nu va fi salvat local.';
    } else {
        outputElement.textContent = '⏳ Se generează testul...';
    }

    try {
        const headers = { 'Content-Type': 'application/json' };
        if (token) headers['Authorization'] = `Bearer ${token}`;

        const response = await fetch(`${window.location.origin}/generate-test`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ 
                category, 
                count, 
                min_difficulty: minDifficulty, 
                max_difficulty: maxDifficulty, 
                role, 
                exercise_types: types 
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
            const listContainer = document.getElementById('test-questions-list');
            if (listContainer) listContainer.textContent = 'Nu există întrebări pentru criteriile selectate.';
            return;
        }

        lastGeneratedQuestions = questions;
        currentQuestionIndex = -1;
        lastScore = 0;
        renderTestQuestions(questions);
        loadFirstQuestion();
        
        outputElement.textContent = `✅ Test generat: ${questions.length} întrebări.`;

    } catch (error) {
        outputElement.textContent = '❌ Eroare la generare: ' + error.message;
    }
}

// ============================================================
// RENDER LISTĂ ÎNTREBĂRI
// ============================================================
function renderQuestionList(questions) {
    const listContainer = document.getElementById('test-questions-list');
    if (!listContainer) return;
    
    if (!questions || !questions.length) {
        listContainer.textContent = 'Nu există întrebări generate.';
        return;
    }
    
    const items = questions.map((item, index) => {
        // Suportă atât 'exercise_type' cât și 'tip'
        const type = item.exercise_type || item.tip || 'scris';
        const questionText = item.question || item.text || 'Fără enunț';
        const difficulty = item.difficulty || '?';
        return `${index + 1}. [${type.toUpperCase()}] [Dificultate ${difficulty}] ${questionText.substring(0, 80)}${questionText.length > 80 ? '...' : ''}`;
    });
    listContainer.innerHTML = items.join('<br>');
}

function renderTestQuestions(questions) {
    renderQuestionList(questions);
    const outputElement = document.getElementById('test-output');
    if (outputElement) {
        outputElement.textContent = `✅ Test generat: ${questions.length} întrebări.`;
    }
}

// ============================================================
// UPDATE SCORE DISPLAY
// ============================================================
function updateCodeScoreDisplay(score) {
    const scoreContainer = document.getElementById('code-score');
    if (!scoreContainer) return;
    scoreContainer.textContent = `🎯 Punctaj: ${score} / 100`;
}

function updateQuestionTypeLabel(type) {
    const typeContainer = document.getElementById('question-type');
    if (!typeContainer) return;
    typeContainer.textContent = `📋 Tip exercițiu: ${(type || 'scris').toUpperCase()}`;
}

function showFeedback(message, isSuccess = false) {
    const feedback = document.getElementById('solution-feedback');
    if (feedback) {
        feedback.textContent = message;
        feedback.style.display = 'block';
        feedback.style.color = isSuccess ? 'var(--success)' : 'var(--text-primary)';
    }
}

// ============================================================
// RESET SECȚIUNI RĂSPUNS
// ============================================================
function resetAnswerSections() {
    const codeSection = document.getElementById('code-answer-section');
    const grilaSection = document.getElementById('grila-answer-section');
    const writtenSection = document.getElementById('written-answer-section');
    if (codeSection) codeSection.style.display = 'none';
    if (grilaSection) grilaSection.style.display = 'none';
    if (writtenSection) writtenSection.style.display = 'none';
}

// ============================================================
// SETEAZĂ ÎNTREBARE ACTIVĂ
// ============================================================
function setActiveQuestion(question, index) {
    const promptContainer = document.getElementById('code-question-prompt');
    const hintContainer = document.getElementById('code-hint');
    const solutionContainer = document.getElementById('code-solution');
    
    if (!promptContainer || !hintContainer || !solutionContainer) return;

    currentQuestion = question;
    currentQuestionIndex = index;
    codeRunAttempts = 0;
    lastScore = 0;
    
    // Suportă atât 'question' cât și 'text'
    promptContainer.textContent = question.question || question.text || 'Fără enunț';
    hintContainer.textContent = question.hint || question.cerinte || 'Acest exercițiu nu are hint disponibil.';
    solutionContainer.textContent = '🔒 Soluția este ascunsă. Rezolvă exercițiul pentru a o vedea.';
    solutionContainer.style.color = 'var(--text-secondary)';
    
    updateCodeScoreDisplay(lastScore);
    
    const type = question.exercise_type || question.tip || 'scris';
    updateQuestionTypeLabel(type);
    resetAnswerSections();
    showFeedback('');

    const typeLower = type.toLowerCase();
    if (typeLower === 'cod') {
        const codeSection = document.getElementById('code-answer-section');
        const editor = document.getElementById('test-code-editor');
        if (codeSection && editor) {
            codeSection.style.display = 'block';
            editor.value = question.code_stub || '';
        }
    } else if (typeLower === 'grila') {
        const grilaSection = document.getElementById('grila-answer-section');
        const codeSection = document.getElementById('code-answer-section');
        if (codeSection) codeSection.style.display = 'none';
        if (grilaSection) {
            grilaSection.style.display = 'block';
            renderGrilaOptions(question.options || question.optiuni || []);
        }
    } else if (typeLower === 'scris') {
        const codeSection = document.getElementById('code-answer-section');
        const writtenSection = document.getElementById('written-answer-section');
        const writtenInput = document.getElementById('test-written-answer');
        if (codeSection) codeSection.style.display = 'none';
        if (writtenSection && writtenInput) {
            writtenSection.style.display = 'block';
            writtenInput.value = '';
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
    
    optionsContainer.innerHTML = options.map((option, index) => {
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
// ÎNCARCĂ PRIMA ÎNTREBARE
// ============================================================
function loadFirstQuestion() {
    if (!lastGeneratedQuestions.length) {
        showFeedback('⚠️ Generează un test pentru a începe.');
        return;
    }
    setActiveQuestion(lastGeneratedQuestions[0], 0);
}

// ============================================================
// ÎNCARCĂ URMĂTOAREA ÎNTREBARE
// ============================================================
function loadNextQuestion() {
    if (!lastGeneratedQuestions.length) {
        showFeedback('⚠️ Nu există întrebări disponibile.');
        return false;
    }
    const nextIndex = currentQuestionIndex + 1;
    if (nextIndex >= lastGeneratedQuestions.length) {
        showFeedback('🎉 Ai terminat toate întrebările din test!');
        currentQuestion = null;
        updateQuestionTypeLabel('Niciunul');
        return false;
    }
    setActiveQuestion(lastGeneratedQuestions[nextIndex], nextIndex);
    return true;
}

// ============================================================
// TRIMITE SOLUȚIA
// ============================================================
async function submitSolution() {
    const outputElement = document.getElementById('question-result');
    if (!currentQuestion) {
        showFeedback('⚠️ Nu există un exercițiu activ. Generează un test mai întâi.');
        return;
    }

    const type = (currentQuestion.exercise_type || currentQuestion.tip || '').toLowerCase();
    outputElement.className = 'feedback-box';

    if (type === 'cod') {
        const code = document.getElementById('test-code-editor').value;
        if (!code.trim()) {
            showFeedback('⚠️ Scrie soluția în editor înainte să trimiți.');
            return;
        }
        outputElement.textContent = '⏳ Se verifică soluția C++...';
        await evaluateCodeSubmission(code, outputElement, true);
    } else if (type === 'grila') {
        const selected = document.querySelector('input[name="grila-answer"]:checked');
        if (!selected) {
            showFeedback('⚠️ Alege o variantă înainte să trimiți.');
            return;
        }
        evaluateGrilaSubmission(selected.value, outputElement);
    } else if (type === 'scris') {
        const answer = document.getElementById('test-written-answer').value;
        if (!answer.trim()) {
            showFeedback('⚠️ Scrie un răspuns înainte să trimiți.');
            return;
        }
        evaluateWrittenSubmission(answer, outputElement);
    } else {
        showFeedback('⚠️ Tip de exercițiu necunoscut.');
    }
}

// ============================================================
// RULEAZĂ CODUL CURENT
// ============================================================
function runCurrentCode() {
    if (!currentQuestion) {
        showFeedback('⚠️ Nu există un exercițiu activ.');
        return;
    }
    
    const type = (currentQuestion.exercise_type || currentQuestion.tip || '').toLowerCase();
    if (type !== 'cod') {
        showFeedback('⚠️ Acest exercițiu nu este de tip cod.');
        return;
    }
    
    const code = document.getElementById('test-code-editor').value;
    const outputElement = document.getElementById('question-result');
    if (!code.trim()) {
        showFeedback('⚠️ Scrie codul în editor înainte să rulezi.');
        return;
    }
    outputElement.textContent = '⏳ Se rulează codul...';
    evaluateCodeSubmission(code, outputElement, false);
}

// ============================================================
// EVALUEAZĂ COD - CU AUTENTIFICARE
// ============================================================
async function evaluateCodeSubmission(code, outputElement, advanceOnSuccess = false) {
    const token = localStorage.getItem('accessToken');
    
    try {
        const response = await fetch(`${window.location.origin}/compile`, {
            method: 'POST',
            headers: { 
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({ code, language: 'cpp' })
        });

        const result = await response.json();
        if (!response.ok) {
            outputElement.textContent = `❌ Eroare server: ${result.detail || JSON.stringify(result)}`;
            outputElement.className = 'feedback-box wrong';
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
            outputElement.className = 'feedback-box correct';
            showFeedback('✅ Soluția este corectă!', true);
            
            // AFIȘEAZĂ SOLUȚIA CORECTĂ
            showSolution();
            
            if (advanceOnSuccess) {
                setTimeout(() => {
                    const advanced = loadNextQuestion();
                    if (advanced) {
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
            
            // Verifică dacă trebuie să afișeze soluția
            const barem = currentQuestion.barem || currentQuestion.answer || currentQuestion.solution_code;
            if (codeRunAttempts >= MAX_ATTEMPTS_BEFORE_SOLUTION && barem) {
                showSolution();
                showFeedback(`💡 Ai depășit numărul de încercări. Iată soluția corectă.`);
            } else {
                const remaining = MAX_ATTEMPTS_BEFORE_SOLUTION - codeRunAttempts;
                showFeedback(`❌ Soluția nu este corectă. Mai ai ${remaining} încercări înainte de a vedea soluția.`);
            }
        }
    } catch (error) {
        outputElement.textContent = '❌ Eroare la rulare: ' + error.message;
        outputElement.className = 'feedback-box wrong';
        showFeedback('A apărut o eroare la verificarea codului.');
    }
}

// ============================================================
// EVALUEAZĂ GRILĂ
// ============================================================
function evaluateGrilaSubmission(answer, outputElement) {
    // Găsește răspunsul corect din optiuni
    const optiuni = currentQuestion.options || currentQuestion.optiuni || [];
    const raspunsCorect = currentQuestion.raspuns_corect || currentQuestion.answer_index || 0;
    const expected = optiuni[raspunsCorect] || '';
    
    const success = answer.trim() === expected.trim();
    lastScore = success ? 100 : 0;
    updateCodeScoreDisplay(lastScore);
    
    if (success) {
        outputElement.textContent = '✅ Răspuns corect!';
        outputElement.className = 'feedback-box correct';
        showFeedback('🎉 Felicitări! Treci la următorul exercițiu.', true);
        showSolution();
        setTimeout(() => {
            loadNextQuestion();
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
    const expected = normalizeText(currentQuestion.barem || currentQuestion.answer || '');
    const success = expected && normalizedAnswer === expected;
    lastScore = success ? 100 : 0;
    updateCodeScoreDisplay(lastScore);
    
    if (success) {
        outputElement.textContent = '✅ Răspuns corect!';
        outputElement.className = 'feedback-box correct';
        showFeedback('🎉 Felicitări! Treci la următorul exercițiu.', true);
        showSolution();
        setTimeout(() => {
            loadNextQuestion();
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
    const solutionContainer = document.getElementById('code-solution');
    if (!solutionContainer) return;
    
    const solution = currentQuestion.barem || currentQuestion.answer || currentQuestion.solution_code || '';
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
function normalizeText(text) {
    return text.trim().toLowerCase().replace(/\s+/g, ' ').replace(/[^a-z0-9 ]/g, '');
}

// ============================================================
// ÎNCARCĂ URMĂTOAREA ÎNTREBARE (BUTON)
// ============================================================
function nextQuestion() {
    if (currentQuestionIndex < lastGeneratedQuestions.length - 1) {
        loadNextQuestion();
        const resultElement = document.getElementById('question-result');
        if (resultElement) {
            resultElement.textContent = '';
            resultElement.className = 'feedback-box';
        }
    } else {
        showFeedback('🎉 Ai terminat toate întrebările din test!');
    }
}

// ============================================================
// ÎNCARCĂ ÎNTREBAREA ANTERIOARĂ
// ============================================================
function prevQuestion() {
    if (currentQuestionIndex > 0) {
        setActiveQuestion(lastGeneratedQuestions[currentQuestionIndex - 1], currentQuestionIndex - 1);
        const resultElement = document.getElementById('question-result');
        if (resultElement) {
            resultElement.textContent = '';
            resultElement.className = 'feedback-box';
        }
    }
}
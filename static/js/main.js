
(() => {
  const fileInput = document.getElementById('document-file');
  const dropZone = document.getElementById('drop-zone');
  const fileSelected = document.getElementById('file-selected');
  const fileName = document.getElementById('file-name');
  const fileSize = document.getElementById('file-size');
  const fileError = document.getElementById('file-error');
  const sourceText = document.getElementById('source-text');
  const editor = document.getElementById('summary-editor');
  const preview = document.getElementById('summary-preview');
  const emptyState = document.getElementById('empty-state');
  const editorArea = document.getElementById('editor-area');
  const resultActions = document.getElementById('result-actions');
  const formMessage = document.getElementById('form-message');
  const resultStatus = document.getElementById('result-status');

  let selectedFile = null;
  let currentView = 'edit';
  let savedSummaries = [];
  let active = {id:null, length:'short', structure:'theses'};
  const indicator = document.getElementById('save-indicator');
  const saveButton = document.getElementById('save-copy');
  const uid = document.body.dataset.user;
  window.addEventListener('pageshow', event => {
    if (event.persisted) location.reload();
  });

  const generateButton = document.getElementById('generate-button');
  const generateButtonText = generateButton.querySelector('span:first-child');
  const originalButtonText = generateButtonText.textContent;

  const formatBytes = (bytes) => bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} КБ`
    : `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;

  function setFormMessage(message) {
    formMessage.textContent = message;
  }

  function setResultStatus(message) {
    const indicator = resultStatus.querySelector('i') || document.createElement('i');

    resultStatus.replaceChildren(
      indicator,
      document.createTextNode(` ${message}`)
    );
  }

  function showFile(file) {
    fileError.textContent = '';

    const allowed = ['pdf', 'docx', 'txt'];
    const extension = file.name.split('.').pop().toLowerCase();

    if (!allowed.includes(extension)) {
      fileError.textContent =
        'Неподдерживаемый формат. Выбери PDF, DOCX или TXT.';

      fileInput.value = '';
      selectedFile = null;
      fileSelected.hidden = true;
      return;
    }

    selectedFile = file;
    fileName.textContent = file.name;
    fileSize.textContent = formatBytes(file.size);
    fileSelected.hidden = false;
  }

  fileInput.addEventListener('change', () => {
    if (fileInput.files[0]) {
      showFile(fileInput.files[0]);
    }
  });

  document.getElementById('remove-file').addEventListener('click', () => {
    selectedFile = null;
    fileInput.value = '';
    fileSelected.hidden = true;
    fileError.textContent = '';
  });

  ['dragenter', 'dragover'].forEach(type => {
    dropZone.addEventListener(type, event => {
      event.preventDefault();
      dropZone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach(type => {
    dropZone.addEventListener(type, event => {
      event.preventDefault();
      dropZone.classList.remove('dragover');
    });
  });

  dropZone.addEventListener('drop', event => {
    const file = event.dataTransfer.files[0];

    if (file) {
      showFile(file);
    }
  });

  document.querySelectorAll('[data-source-tab]').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('[data-source-tab]').forEach(item => {
        item.classList.toggle('active', item === tab);
        item.setAttribute(
          'aria-selected',
          item === tab ? 'true' : 'false'
        );
      });

      document.querySelectorAll('[data-source-panel]').forEach(panel => {
        panel.hidden = panel.dataset.sourcePanel !== tab.dataset.sourceTab;
      });

      setFormMessage('');
    });
  });

  sourceText.addEventListener('input', () => {
    document.getElementById('source-counter').textContent =
      `${sourceText.value.length.toLocaleString('ru-RU')} символов`;
  });

  function escapeHtml(value) {
    return value.replace(/[&<>"']/g, char => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    })[char]);
  }

  // Простой Markdown-предпросмотр для текущей версии MVP.
function renderMarkdown(markdown) {
  const lines = escapeHtml(markdown).split('\n');
  const result = [];

  let listType = null;
  let listItems = [];
  let paragraphLines = [];

  function formatInline(text) {
    return text
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>');
  }

  function closeParagraph() {
    if (paragraphLines.length === 0) return;

    result.push(`<p>${paragraphLines.join('<br>')}</p>`);
    paragraphLines = [];
  }

  function closeList() {
    if (!listType) return;

    const tag = listType === 'ordered' ? 'ol' : 'ul';

    result.push(
      `<${tag}>${listItems.map(item => `<li>${item}</li>`).join('')}</${tag}>`
    );

    listType = null;
    listItems = [];
  }

  for (const line of lines) {
    const orderedMatch = line.match(/^\s*\d+\.\s+(.+)$/);
    const unorderedMatch = line.match(/^\s*[-*]\s+(.+)$/);

    if (orderedMatch) {
      closeParagraph();

      if (listType !== 'ordered') {
        closeList();
        listType = 'ordered';
      }

      listItems.push(formatInline(orderedMatch[1]));
      continue;
    }

    if (unorderedMatch) {
      closeParagraph();

      if (listType !== 'unordered') {
        closeList();
        listType = 'unordered';
      }

      listItems.push(formatInline(unorderedMatch[1]));
      continue;
    }

    closeList();

    if (line.trim() === '') {
      closeParagraph();
      continue;
    }

    const headingMatch = line.match(/^(#{1,3})\s+(.+)$/);

    if (headingMatch) {
      closeParagraph();

      const level = headingMatch[1].length;
      const content = formatInline(headingMatch[2]);

      result.push(`<h${level}>${content}</h${level}>`);
      continue;
    }

    paragraphLines.push(formatInline(line));
  }

  closeParagraph();
  closeList();

  return result.join('');
}

  function updatePreview() {
    preview.innerHTML = renderMarkdown(editor.value);
  }

  function setView(view) {
    currentView = view;

    document.querySelectorAll('[data-view]').forEach(tab => {
      tab.classList.toggle('active', tab.dataset.view === view);
    });

    editor.hidden = view !== 'edit';
    preview.hidden = view !== 'preview';

    if (view === 'preview') {
      updatePreview();
    }
  }

  document.querySelectorAll('[data-view]').forEach(tab => {
    tab.addEventListener('click', () => setView(tab.dataset.view));
  });

  function insertMarkdown(before, after = before, placeholder = 'текст') {
    const start = editor.selectionStart;
    const end = editor.selectionEnd;
    const selected = editor.value.slice(start, end) || placeholder;

    editor.setRangeText(
      `${before}${selected}${after}`,
      start,
      end,
      'select'
    );

    editor.focus();
    updatePreview();
  }

  document.querySelectorAll('[data-format]').forEach(button => {
    button.addEventListener('click', () => {
      const format = button.dataset.format;

      if (format === 'bold') insertMarkdown('**');
      if (format === 'italic') insertMarkdown('*');
      if (format === 'heading') {
        insertMarkdown('## ', '', 'Заголовок');
      }
      if (format === 'ul') {
        insertMarkdown('- ', '', 'Новый пункт');
      }
      if (format === 'ol') {
        insertMarkdown('1. ', '', 'Новый пункт');
      }
    });
  });

  editor.addEventListener('input', () => {
    document.getElementById('save-indicator').textContent =
      'Есть несохранённые изменения';

    if (currentView === 'preview') {
      updatePreview();
    }
  });

  // Преобразуем ошибки сервера в понятные сообщения.
  function getErrorMessage(response, data) {
    if (response.status === 400) {
      return typeof data?.detail === 'string'
        ? data.detail
        : 'Не удалось обработать документ. Проверь его содержимое.';
    }

    if (response.status === 413) {
      return 'Файл слишком большой для обработки.';
    }

    if (response.status === 422) {
      return 'Не удалось обработать запрос. Проверь файл и настройки.';
    }

    if (response.status === 503) {
      return 'Сервис генерации сейчас недоступен. Попробуй немного позже.';
    }

    if (response.status >= 500) {
      return 'На сервере произошла ошибка. Попробуй повторить запрос позже.';
    }

    if (typeof data?.detail === 'string') {
      return data.detail;
    }

    return `Не удалось создать конспект. Код ошибки: ${response.status}`;
  }

  generateButton.addEventListener('click', async () => {
    if (generateButton.disabled) {
      return;
    }

    const activeTab = document.querySelector(
      '[data-source-tab].active'
    )?.dataset.sourceTab;

    const pasted = sourceText.value.trim();

    setFormMessage('');

    if (activeTab === 'file' && !selectedFile) {
      setFormMessage('Сначала выбери файл для загрузки.');
      return;
    }

    if (activeTab === 'text' && !pasted) {
      setFormMessage('Вставь текст, из которого нужно сделать конспект.');
      return;
    }

    if (activeTab === 'file' && selectedFile.size === 0) {
      setFormMessage('Файл пустой. Выбери другой документ.');
      return;
    }

    const length = document.querySelector(
      'input[name="length"]:checked'
    ).value;

    const checked = document.querySelector(
      'input[name="structure"]:checked'
    ).value;

    const structure = checked === 'blocks' ? 'blocks' : 'theses';

    let url;
    let options;

    if (activeTab === 'file') {
      const body = new FormData();

      body.append('file', selectedFile);
      body.append('length', length);
      body.append('structure', structure);

      url = '/api/summarize';
      options = {
        method: 'POST',
        body
      };
    } else {
      url = '/api/summarize-text';

      options = {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          text: pasted,
          length,
          structure
        })
      };
    }

    // Показываем, что приложение обрабатывает запрос.
    generateButton.disabled = true;
    generateButtonText.textContent = 'Обрабатываем...';

    setResultStatus('Создаём конспект...');
    setFormMessage('');

    try {
      const response = await fetch(url, options);
      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(getErrorMessage(response, data));
      }

      if (
        !data ||
        typeof data.summary !== 'string' ||
        typeof data.title !== 'string'
      ) {
        throw new Error(
          'Сервер вернул некорректный ответ. Попробуй повторить запрос.'
        );
      }

      const title = data.title.replace(/\.(pdf|docx|txt)$/i, '');

      active = {id:null, length, structure};
      editor.value = `# ${title}\n\n${data.summary}`;

      emptyState.hidden = true;
      editorArea.hidden = false;
      resultActions.hidden = false;

      setResultStatus('Конспект готов');
      setView('edit');

      document.getElementById('save-indicator').textContent =
        'Изменения ещё не сохранены';

      setFormMessage('');
    } catch (error) {
      setResultStatus('Не удалось создать конспект');

      if (error instanceof TypeError) {
        setFormMessage(
          'Не удалось связаться с сервером. Проверь, запущено ли приложение.'
        );
      } else {
        setFormMessage(
          error.message || 'Произошла неизвестная ошибка. Попробуй ещё раз.'
        );
      }
    } finally {
      // Возвращаем кнопку в исходное состояние.
      generateButton.disabled = false;
      generateButtonText.textContent = originalButtonText;
    }
  });

  async function libraryRequest(path = '', options = {}) {
    const response = await fetch('/api/summaries' + path, {
      ...options, headers: {'Content-Type':'application/json', 'X-Account':uid}
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Ошибка библиотеки');
    return data;
  }

  saveButton.addEventListener('click', async () => {
    if (!uid) {
      sessionStorage.setItem('pendingNote', JSON.stringify({...active, content:editor.value}));
      location.assign('/login');
      return;
    }
    const content = editor.value;
    const title = content.split('\n').find(line => line.trim())?.replace(/^#\s+/, '') || 'Новый конспект';
    const current = active;
    saveButton.disabled = true;
    try {
      const row = await libraryRequest('', {
        method:'POST', body:JSON.stringify({...current, title, content})
      });
      current.id = row.id;
      savedSummaries = [{...current, ...row, content}, ...savedSummaries.filter(n => n.id !== row.id)];
      renderLibrary();
      if (current === active && content === editor.value) indicator.textContent = 'Сохранено в библиотеке';
    } catch (error) {
      indicator.textContent = error.message;
    } finally {
      saveButton.disabled = false;
    }
  });

  function openNote(item) {
    active = {id:item.id, length:item.length, structure:item.structure};
    editor.value = item.content;
    emptyState.hidden = true;
    editorArea.hidden = false;
    resultActions.hidden = false;
    setResultStatus(item.id ? 'Сохранённый конспект' : 'Конспект готов');
    setView('edit');
    indicator.textContent = item.id ? 'Открыта сохранённая версия' : 'Нажми «Сохранить конспект», чтобы добавить его в библиотеку';
    editor.scrollIntoView({block:'center'});
  }

  function renderLibrary() {
    const list = document.getElementById('library-list');
    const empty = document.getElementById('library-empty');

    list.innerHTML = '';

    empty.hidden = savedSummaries.length > 0;

    document.getElementById('library-count').textContent =
      `${savedSummaries.length} ${
        savedSummaries.length === 1 ? 'документ' : 'документов'
      }`;

    savedSummaries.forEach(item => {
      const row = document.createElement('div');
      row.className = 'library-item';

      const title = document.createElement('span');
      title.className = 'library-item-title';
      title.textContent = item.title;

      const date = document.createElement('small');
      date.textContent = item.date;

      const open = document.createElement('button');
      open.type = 'button';
      open.textContent = 'Открыть';

      open.addEventListener('click', () => openNote(item));

      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'delete-item';
      remove.textContent = 'Удалить';

      remove.addEventListener('click', async () => {
        if (!confirm('Удалить конспект из библиотеки?')) return;
        try {
          await libraryRequest('/' + item.id, {method:'DELETE'});
        } catch (error) {
          alert(error.message);
          return;
        }
        if (active.id === item.id) {
          active.id = null;
          indicator.textContent = 'Удалено из библиотеки';
        }
        savedSummaries = savedSummaries.filter(
          saved => saved.id !== item.id
        );

        renderLibrary();
      });

      row.append(title, date, open, remove);
      list.append(row);
    });
  }
  const initial = JSON.parse(document.getElementById('initial').textContent);
  if (initial) openNote({...active, content:initial});
  if (uid) {
    saveButton.disabled = true;
    libraryRequest().then(items => {
      savedSummaries = items;
      renderLibrary();
      const id = Number(new URLSearchParams(location.search).get('note'));
      const item = items.find(n => n.id === id);
      if (item) openNote(item);
      else if (location.hash === '#library') document.getElementById('library').scrollIntoView();
      else if (!initial && sessionStorage.getItem('pendingNote')) {
        openNote(JSON.parse(sessionStorage.getItem('pendingNote')));
        sessionStorage.removeItem('pendingNote');
      }
    }).catch(error => {
      document.getElementById('library-empty').textContent = error.message;
    }).finally(() => { saveButton.disabled = false; });
  }
document.getElementById('download-pdf').addEventListener('click', () => {
    if (!editor.value.trim()) {
      indicator.textContent = 'Конспект пустой, экспортировать нечего';
      return;
    }

    let area = document.getElementById('print-area');
    if (!area) {
      area = document.createElement('article');
      area.id = 'print-area';
      document.body.append(area);
    }
    area.innerHTML = renderMarkdown(editor.value);

    // Название вкладки браузер предлагает как имя PDF-файла
    const oldTitle = document.title;
    const firstLine = editor.value.split('\n').find(line => line.trim()) || 'Конспект';
    document.title = firstLine.replace(/^#+\s*/, '').replace(/[\\/:*?»<>|]/g, '').trim() || 'Конспект';

    window.addEventListener('afterprint', () => {
      document.title = oldTitle;
    }, { once: true });

    window.print();
  });
})();

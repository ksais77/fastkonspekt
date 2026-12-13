CREATE TABLE summary_types (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(50) NOT NULL UNIQUE,
    min_percent INT NOT NULL,
    max_percent INT NOT NULL
);

CREATE TABLE summary_types (
    id         SERIAL PRIMARY KEY,
    code       VARCHAR(20) NOT NULL UNIQUE,
    name       VARCHAR(50) NOT NULL UNIQUE,
    share      NUMERIC(3,2) NOT NULL,
    min_words  INT NOT NULL,
    max_words  INT NOT NULL
);

INSERT INTO summary_types (code, name, share, min_words, max_words) VALUES
('short',    'Краткий',   0.05,  60, 150),
('medium',   'Средний',   0.12, 120, 300),
('detailed', 'Подробный', 0.25, 200, 400);

CREATE TABLE summary_structures (
    id    SERIAL PRIMARY KEY,
    name  VARCHAR(50) NOT NULL UNIQUE
);

INSERT INTO summary_structures (name) VALUES
('Список тезисов'),
('Блоки с подзаголовками');

CREATE TABLE users (
    id             SERIAL PRIMARY KEY,
    email          VARCHAR(255) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id                SERIAL PRIMARY KEY,
    user_id           INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    original_filename VARCHAR(255),
    file_format       VARCHAR(10),
    file_path         VARCHAR(500),
    extracted_text    TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE summaries (
    id            SERIAL PRIMARY KEY,
    user_id       INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id   INT REFERENCES documents(id) ON DELETE SET NULL,
    type_id       INT NOT NULL REFERENCES summary_types(id),
    structure_id  INT NOT NULL REFERENCES summary_structures(id),
    title         VARCHAR(255) NOT NULL,
    content       TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Users, profiles, ideas and everything computed about them (Project guide section 2)
CREATE TABLE users (
    id text PRIMARY KEY,
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
    user_id text PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    skills text[] NOT NULL,
    hours_per_week double precision NOT NULL,
    weeks_available integer NOT NULL,
    team_size integer NOT NULL,
    compute text NOT NULL,
    goal text NOT NULL,
    interests text[] NOT NULL,
    version integer NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ideas (
    id text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title text NOT NULL,
    source text NOT NULL CHECK (source IN ('own', 'generated')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ideas_by_user ON ideas (user_id, created_at DESC);

CREATE TABLE idea_versions (
    idea_id text NOT NULL REFERENCES ideas (id) ON DELETE CASCADE,
    version integer NOT NULL,
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (idea_id, version)
);

CREATE TABLE verdicts (
    idea_id text NOT NULL,
    version integer NOT NULL,
    verdict text NOT NULL,
    stability text NOT NULL,
    score double precision,
    confidence double precision NOT NULL,
    record jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (idea_id, version),
    FOREIGN KEY (idea_id, version) REFERENCES idea_versions (idea_id, version) ON DELETE CASCADE
);

CREATE TABLE dimension_scores (
    idea_id text NOT NULL,
    version integer NOT NULL,
    dimension text NOT NULL,
    score double precision,
    confidence double precision NOT NULL,
    evidence_ids text[] NOT NULL,
    PRIMARY KEY (idea_id, version, dimension),
    FOREIGN KEY (idea_id, version) REFERENCES verdicts (idea_id, version) ON DELETE CASCADE
);

CREATE TABLE approvals (
    id bigserial PRIMARY KEY,
    run_id text NOT NULL,
    action text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('approved', 'declined')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE traces_index (
    run_id text PRIMARY KEY,
    user_id text NOT NULL,
    status text NOT NULL,
    cost_usd double precision NOT NULL,
    latency_ms bigint NOT NULL,
    snapshot jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE conversations (
    id bigserial PRIMARY KEY,
    idea_id text NOT NULL REFERENCES ideas (id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('user', 'system')),
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversations_by_idea ON conversations (idea_id, id);

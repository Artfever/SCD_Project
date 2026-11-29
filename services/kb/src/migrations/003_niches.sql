CREATE TABLE niches (
    id          text PRIMARY KEY,
    name        text NOT NULL,
    terms       text[] NOT NULL,
    size        integer NOT NULL,
    trend_slope real NOT NULL,
    status      text NOT NULL
);

CREATE TABLE niche_cards (
    niche_id text NOT NULL REFERENCES niches ON DELETE CASCADE,
    card_id  text NOT NULL REFERENCES cards ON DELETE CASCADE,
    PRIMARY KEY (niche_id, card_id)
);
CREATE INDEX niche_cards_card ON niche_cards (card_id);

CREATE TABLE niche_stats (
    niche_id text NOT NULL REFERENCES niches ON DELETE CASCADE,
    month    date NOT NULL,
    launches integer NOT NULL,
    share    real NOT NULL,
    PRIMARY KEY (niche_id, month)
);

CREATE TABLE gaps (
    id           text PRIMARY KEY,
    niche_id     text NOT NULL REFERENCES niches ON DELETE CASCADE,
    description  text NOT NULL,
    evidence_ids text[] NOT NULL,
    complaints   integer NOT NULL,
    sources      integer NOT NULL,
    score        real NOT NULL
);

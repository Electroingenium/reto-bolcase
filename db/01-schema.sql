BEGIN;

CREATE TABLE IF NOT EXISTS historical_offers (
    id integer PRIMARY KEY,
    fecha date NOT NULL,
    medida text NOT NULL,
    marca text NOT NULL,
    cliente text NOT NULL,
    pcompra double precision NOT NULL,
    pvp double precision NOT NULL,
    resultado text NOT NULL
);

CREATE TABLE IF NOT EXISTS market_indices (
    mes date PRIMARY KEY,
    ipc double precision,
    caucho double precision
);

CREATE TABLE IF NOT EXISTS quotes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    fecha date NOT NULL,
    medida text NOT NULL,
    marca text NOT NULL,
    cliente text NOT NULL,
    pcompra double precision NOT NULL,
    result jsonb NOT NULL
);

COMMIT;

-- Every LLM call, with its full request and response, so any run can be replayed exactly.
-- run_id and step_id get their foreign keys once the engine's tables exist.
CREATE TABLE llm_calls (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint,
    step_id bigint,
    model text NOT NULL,
    prompt_hash text NOT NULL,
    params jsonb NOT NULL,
    request jsonb NOT NULL,
    response jsonb,
    input_tokens integer NOT NULL,
    output_tokens integer NOT NULL,
    latency_ms integer NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('ok', 'invalid_output', 'error')),
    error text,
    cache_hit boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- The response cache and replay look calls up by model, prompt hash and parameters.
CREATE INDEX llm_calls_recordings ON llm_calls (model, prompt_hash) WHERE response IS NOT NULL;

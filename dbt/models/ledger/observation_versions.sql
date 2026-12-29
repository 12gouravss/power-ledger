{{ config(
    materialized='incremental',
    file_format='delta',
    incremental_strategy='merge' if target.type != 'duckdb' else 'delete+insert',
    unique_key=['source', 'series', 'ts_utc', 'valid_from'],
    on_schema_change='fail'
) }}
-- One row per version of a number, with the time span in which it was the newest one.
-- An incremental run reads the new rows plus the full history of the numbers they touch,
-- because a correction also closes the version before it.
with arrived as (
    select * from {{ ref('stg_observations') }}
),
{% if is_incremental() %}
touched as (
    select distinct source, series, ts_utc
    from arrived
    where seen_at > (select max(valid_from) from {{ this }})
),
{% endif %}
relevant as (
    select a.*
    from arrived a
    {% if is_incremental() %}
    inner join touched t
        on a.source = t.source and a.series = t.series and a.ts_utc = t.ts_utc
    {% endif %}
)
select
    source,
    series,
    ts_utc,
    value,
    seen_at as valid_from,
    lead(seen_at) over (partition by source, series, ts_utc order by seen_at) as valid_to,
    cast(row_number() over (partition by source, series, ts_utc order by seen_at) as int) as version,
    value - lag(value) over (partition by source, series, ts_utc order by seen_at) as changed_by,
    run_id
from relevant

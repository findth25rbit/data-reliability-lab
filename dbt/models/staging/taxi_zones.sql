-- 택시 구역 1개 = 1행. 씨앗 파일(seeds/taxi_zone_lookup.csv)의 이름·타입만 정리한다.
select
    locationid::integer  as location_id,
    borough::text        as borough,
    zone::text           as zone,
    service_zone::text   as service_zone
from {{ ref('taxi_zone_lookup') }}

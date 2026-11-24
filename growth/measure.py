from datetime import datetime, timezone
from urllib.parse import urlsplit


def now():
    return datetime.now(timezone.utc).isoformat()


def intent_score(weights, observations):
    if set(observations) - set(weights):
        raise ValueError("评分维度不在方案定义中")
    for value in observations.values():
        if value is not None and (type(value) not in (float, int) or not 0 <= value <= 100):
            raise ValueError("各维度填写 0–100 或 null")
    covered = {key:value for key,value in observations.items() if value is not None and weights[key] > 0}
    coverage = sum(weights[key] for key in covered)
    return dict(coverage=coverage, score=round(sum(weights[key]*value for key,value in covered.items()) / 100,2)
                if abs(coverage - 100) < 0.000001 else None)


def aggregate_geo(rows):
    cohorts = {}
    for row in rows:
        key = tuple(row.get(k,"unknown") for k in ("engine","market","locale","mode"))
        cell = cohorts.setdefault(key,dict(attempts=0,successes=0,mentions=0,citations=0,recommendations=0))
        cell["attempts"] += 1
        if row["status"] == "success":
            cell["successes"] += 1
            cell["mentions"] += bool(row.get("brand_mentioned"))
            cell["citations"] += bool(row.get("citations"))
            cell["recommendations"] += bool(row.get("brand_recommended"))
    result = []
    for (engine,market,locale,mode), cell in sorted(cohorts.items()):
        valid = cell["successes"]
        result.append(dict(engine=engine,market=market,locale=locale,mode=mode,valid=valid,
                           failed=cell["attempts"]-valid,
                           mention_rate=round(cell["mentions"]/valid,3) if valid else None,
                           recommendation_rate=round(cell["recommendations"]/valid,3) if valid else None,
                           citation_rate=round(cell["citations"]/valid,3) if valid else None))
    return result


def citation_domain(value):
    return urlsplit(value).hostname.lower().rstrip(".")

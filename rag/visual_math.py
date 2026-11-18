import json
import math

import numpy as np
from scipy.integrate import solve_ivp

from .config import ENTRIES_PATH

RELATED = {
    "logistic": ["K025", "K030", "E016", "E017"],
    "limit_cycle": ["K189", "K190", "K191", "E103"],
    "pendulum": ["K023", "K138", "K181", "K182"],
}
MAX_CYCLES = 200
MAX_DAMPING_TIME = 500


def entries_by_id():
    rows = [json.loads(line) for line in ENTRIES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["id"]: row for row in rows}


def citations_for(model):
    entries = entries_by_id()
    citations = []
    seen = set()
    for entry_id in RELATED[model]:
        if entry_id not in entries:
            raise ValueError(f"关联知识条目不存在: {entry_id}")
        entry = entries[entry_id]
        for doc in entry.get("doc_pages", []):
            key = (doc["doc_id"], tuple(doc.get("pages", [])))
            if key in seen:
                continue
            seen.add(key)
            citations.append(doc)
    return citations


def number(params, name, default, minimum=None, maximum=None):
    value = params.get(name, default)
    try:
        value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"参数 {name} 必须是数值") from exc
    if not math.isfinite(value):
        raise ValueError(f"参数 {name} 必须是有限数值")
    if minimum is not None and value < minimum:
        raise ValueError(f"参数 {name} 必须 >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"参数 {name} 必须 <= {maximum}")
    return value


def trajectory(t, x, y):
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("轨迹包含非有限数值")
    return [{"t": float(ti), "x": float(xi), "y": float(yi)} for ti, xi, yi in zip(t, x, y)]


def grid_field(xs, ys, rhs):
    points = []
    for x in xs:
        for y in ys:
            dx, dy = rhs(float(x), float(y))
            if math.isfinite(dx) and math.isfinite(dy):
                points.append({"x": float(x), "y": float(y), "dx": float(dx), "dy": float(dy)})
    return points


def logistic_payload(params):
    r = number(params, "r", 0.6, 0.001, 20)
    K = number(params, "K", 100, 0.001, 1e9)
    y0 = number(params, "y0", 20, 1e-6, 1e9)
    t_end = number(params, "t_end", 20, 0.1, 100)
    t = np.linspace(0, t_end, 500)
    decay = np.exp(-r * t)
    y = K / (1 + (K / y0 - 1) * decay)
    field = grid_field(np.linspace(0, t_end, 18), np.linspace(0, 1.6 * K, 18), lambda _, value: (1, r * value * (1 - value / K)))
    return {
        "model": "logistic",
        "title": "Logistic 方程：方向场与解曲线",
        "formula": "y' = r y (1 - y/K)",
        "params": {"r": r, "K": K, "y0": y0, "t_end": t_end},
        "trajectory": trajectory(t, t, y),
        "field": field,
        "related_entries": RELATED["logistic"],
        "doc_pages": citations_for("logistic"),
        "notes": ["y=0 与 y=K 是平衡解；正初值时解随时间趋近 K。", "箭头表示方向场，曲线表示给定初值的解。"],
    }


def limit_cycle_payload(params):
    r0 = number(params, "r0", 0.5, 0, 100)
    theta0 = number(params, "theta0", 0, -1000, 1000)
    t_end = number(params, "t_end", 20, 0.1, 100)
    x0 = r0 * math.cos(theta0)
    y0 = r0 * math.sin(theta0)

    def rhs(_, state):
        x, y = state
        factor = 1 - x * x - y * y
        return [factor * x + y, factor * y - x]

    t = np.linspace(0, t_end, 500)
    result = solve_ivp(
        rhs,
        (0, t_end),
        [x0, y0],
        method="LSODA",
        t_eval=t,
        max_step=t_end / 200,
        rtol=1e-6,
        atol=1e-8,
    )
    if not result.success:
        raise ValueError("当前参数超出数值积分允许的计算量，请缩小时间范围")
    field = grid_field(np.linspace(-1.7, 1.7, 16), np.linspace(-1.7, 1.7, 16), lambda x, y: (rhs(None, [x, y])))
    return {
        "model": "limit_cycle",
        "title": "极坐标极限环：相平面轨迹与方向场",
        "formula": "x'=(1-x²-y²)x+y；y'=(1-x²-y²)y-x",
        "params": {"r0": r0, "theta0": theta0, "t_end": t_end},
        "trajectory": trajectory(result.t, result.y[0], result.y[1]),
        "field": field,
        "related_entries": RELATED["limit_cycle"],
        "doc_pages": citations_for("limit_cycle"),
        "notes": ["单位圆 x²+y²=1 对应极限环。", "可分别选择圆内、圆外初值观察趋近方式。"],
    }


def pendulum_payload(params):
    g = number(params, "g", 9.81, 0.001, 100)
    length = number(params, "l", 1, 0.001, 100)
    mu = number(params, "mu", 0.1, 0, 100)
    mass = number(params, "m", 1, 0.001, 1000)
    theta0 = number(params, "theta0", 0.8, -100, 100)
    omega0 = number(params, "omega0", 0, -100, 100)
    t_end = number(params, "t_end", 20, 0.1, 100)
    cycles = t_end * math.sqrt(g / length) / (2 * math.pi)
    damping_time = (mu / mass) * t_end
    if cycles > MAX_CYCLES:
        raise ValueError(f"参数使振荡周期数超过 {MAX_CYCLES}，请减小 g/l 或 t_end")
    if damping_time > MAX_DAMPING_TIME:
        raise ValueError(f"参数使阻尼时间尺度过强，请减小 μ/m 或 t_end")
    sample_count = min(5000, max(500, int(math.ceil(cycles * 25))))

    def rhs(_, state):
        theta, omega = state
        return [omega, -(g / length) * math.sin(theta) - (mu / mass) * omega]

    t = np.linspace(0, t_end, sample_count)
    result = solve_ivp(
        rhs,
        (0, t_end),
        [theta0, omega0],
        method="LSODA",
        t_eval=t,
        max_step=t_end / 200,
        rtol=1e-6,
        atol=1e-8,
    )
    if not result.success:
        raise ValueError("当前参数超出数值积分允许的计算量，请缩小时间范围")
    theta = result.y[0]
    omega = result.y[1]
    theta_grid = np.linspace(float(theta.min() - 0.5), float(theta.max() + 0.5), 16)
    omega_grid = np.linspace(float(omega.min() - 0.5), float(omega.max() + 0.5), 16)
    field = grid_field(theta_grid, omega_grid, lambda angle, speed: (rhs(None, [angle, speed])))
    return {
        "model": "pendulum",
        "title": "数学摆：角度—角速度相图",
        "formula": "θ'=ω；ω'=-(g/l)sinθ-(μ/m)ω",
        "params": {"g": g, "l": length, "mu": mu, "m": mass, "theta0": theta0, "omega0": omega0, "t_end": t_end},
        "trajectory": trajectory(result.t, theta, omega),
        "field": field,
        "related_entries": RELATED["pendulum"],
        "doc_pages": citations_for("pendulum"),
        "notes": ["横轴为角度 θ，纵轴为角速度 ω。", "μ>0 时有阻尼；μ=0 时可比较保守情形。", "采样点随振荡频率自适应，避免高频曲线混叠。"],
    }


def phase_payload(model, params):
    if not isinstance(params, dict):
        raise ValueError("params 必须是对象")
    if model == "logistic":
        return logistic_payload(params)
    if model == "limit_cycle":
        return limit_cycle_payload(params)
    if model == "pendulum":
        return pendulum_payload(params)
    raise ValueError(f"不支持的可视化模型: {model}")

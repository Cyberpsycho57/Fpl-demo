import streamlit as st
import requests
import pandas as pd

FPL_API = "https://api.fantasy.premierleague.com/api/"

st.set_page_config(page_title="FPL Assistant", page_icon="⚽", layout="wide")
st.title("⚽ أداة فانتازي البريميرليغ - تشكيلة مقترحة")
st.caption("البيانات من API FPL. الأداة مساعدة وليست ضمانة للنقاط.")


@st.cache_data(ttl=3600)
def load_data():
    boot = requests.get(FPL_API + "bootstrap-static/", timeout=20).json()
    fx = requests.get(FPL_API + "fixtures/", timeout=20).json()
    return boot, fx


def make_tables(boot, fx):
    teams = {t["id"]: t["name"] for t in boot["teams"]}
    rows = []
    for p in boot["elements"]:
        rows.append({
            "id": p["id"],
            "player": p["web_name"],
            "team": teams.get(p["team"], str(p["team"])),
            "position": {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}.get(p["element_type"], "?"),
            "price": p["now_cost"] / 10,
            "total_points": p.get("total_points", 0),
            "avg_points": float(p.get("points_per_game") or 0),
            "form": float(p.get("in_form") or 0),
            "selected": float(p.get("selected_by_percent") or 0),
        })
    players = pd.DataFrame(rows)

    events = pd.DataFrame(boot.get("events", []))
    gw = None
    if not events.empty:
        if "is_current" in events and events["is_current"].any():
            gw = int(events.loc[events["is_current"], "id"].iloc[0])
        elif "is_next" in events and events["is_next"].any():
            gw = int(events.loc[events["is_next"], "id"].iloc[0])
        else:
            gw = int(events["id"].max())

    if fx:
        fx_df = pd.DataFrame(fx)
        fx_gw = fx_df[fx_df["event"] == gw].copy() if gw is not None else fx_df.head(10).copy()
        if not fx_gw.empty:
            fx_gw["home"] = fx_gw["team_h"].map(teams)
            fx_gw["away"] = fx_gw["team_a"].map(teams)
    else:
        fx_gw = pd.DataFrame()

    return players, gw, fx_gw


def best_squad(players, budget=100.0):
    need = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
    counts = {k: 0 for k in need}
    selected = []
    team_counts = {}
    remaining = budget

    p = players.copy()
    if p.empty:
        return pd.DataFrame(), budget

    p["score"] = p["avg_points"] * 3 + p["form"] * 0.5
    p["value"] = p["score"] / p["price"].clip(lower=0.1)

    for _, row in p.sort_values("value", ascending=False).iterrows():
        if len(selected) >= 15:
            break
        pos = row["position"]
        if pos not in need:
            continue
        if counts[pos] >= need[pos]:
            continue
        if row["price"] > remaining:
            continue
        if team_counts.get(row["team"], 0) >= 3:
            continue

        selected.append(row.to_dict())
        remaining -= row["price"]
        counts[pos] += 1
        team_counts[row["team"]] = team_counts.get(row["team"], 0) + 1

    if len(selected) < 15:
        chosen_ids = {x["id"] for x in selected}
        for pos in ["GK", "DEF", "MID", "FWD"]:
            while counts[pos] < need[pos] and len(selected) < 15:
                cand = p[(p["position"] == pos) & (~p["id"].isin(chosen_ids))].sort_values("price")
                placed = False
                for _, row in cand.iterrows():
                    if row["price"] <= remaining and team_counts.get(row["team"], 0) < 3:
                        selected.append(row.to_dict())
                        remaining -= row["price"]
                        counts[pos] += 1
                        team_counts[row["team"]] = team_counts.get(row["team"], 0) + 1
                        chosen_ids.add(row["id"])
                        placed = True
                        break
                if not placed:
                    break

    return pd.DataFrame(selected), remaining


try:
    boot, fx = load_data()
    players, gw, fx_gw = make_tables(boot, fx)
    squad, remaining = best_squad(players, 100.0)
except Exception as e:
    st.error("ما قدرتش أحصل على البيانات. راجع الإنترنت وجرب بعد دقائق.")
    st.exception(e)
    st.stop()

if not squad.empty:
    st.success(f"الجولة: {gw}")

    col1, col2, col3 = st.columns(3)
    col1.metric("عدد اللاعبين", len(squad))
    col2.metric("تكلفة التشكيلة", f"{round(100 - remaining, 1)} مليون")
    col3.metric("ميزانية باقية", f"{round(remaining, 1)} مليون")

    st.subheader("التشكيلة المقترحة (15 لاعب)")
    show = squad[["player", "team", "position", "price", "avg_points", "form", "total_points"]].copy()
    show.columns = ["لاعب", "فريق", "مركز", "السعر (مليون)", "متوسط النقاط", "الشكل", "النقاط الإجمالية"]
    st.dataframe(show, use_container_width=True, hide_index=True)

    st.subheader("ملاحظات سريعة")
    st.write("- التشكيلة تقريبية مبنية على متوسط النقاط والشكل والسعر.")
    st.write("- راجع الإصابات والتشويش من مصدر موثوق قبل اتخاذ القرار.")
    st.write("- هذه التشكيلة من الصفر، وليست مقارنة بفريقك الحالي.")

    st.subheader("مباريات الجولة")
    if not fx_gw.empty:
        st.dataframe(
            fx_gw[["home", "away"]].rename(columns={"home": "المنزل", "away": "الضيف"}),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("ما لقيت مباريات للجولة المختارة.")
else:
    st.warning("ما قدرت صنع تشكيلة. راجع البيانات وجرب مرة ثانية.")

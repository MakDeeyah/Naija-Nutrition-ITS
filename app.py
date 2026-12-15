import streamlit as st
from its_engine import NutritionITS, label

st.set_page_config(page_title="Naija Nutrition Tutor", layout="wide")


@st.cache_resource
def load_its():
    return NutritionITS()


its = load_its()

st.sidebar.title("Naija Nutrition Tutor")
st.sidebar.caption("Learn the food classes and build balanced meals from Nigerian foods.")
name = st.sidebar.text_input("Your first name", value="Ada")
age = st.sidebar.number_input("Your age", min_value=9, max_value=18, value=12)
if "learner" not in st.session_state or st.session_state.get("learner_name") != name:
    st.session_state.learner = its.new_learner(name or "Guest", int(age))
    st.session_state.learner_name = name
    st.session_state.answered = []
learner = st.session_state.learner
st.sidebar.markdown("**Reasoner:** " + ("HermiT" if its.reasoner_ok else "Python fallback (install Java)"))
st.sidebar.info("This app is for learning only. It is not medical or diet advice.")

tab_learn, tab_meal, tab_progress = st.tabs(["Learn and practise", "Build a meal", "My progress"])

with tab_learn:
    q = its.next_question(learner, st.session_state.answered)
    if q is None:
        st.success("You have finished all the questions. Try the meal-building task next!")
    else:
        obj = q.assessesObjective[0]
        st.subheader(label(obj))
        st.caption(f"Difficulty {q.difficultyLevel} of 3. Chosen for you because you have mastered "
                   "the objectives this one depends on.")
        if q.is_a[0].name == "MealBuildingTask":
            st.write(f"**Task:** {q.questionText}")
            st.write("Go to the **Build a meal** tab to do this task.")
        else:
            choice = st.radio(q.questionText, sorted(q.answerOptions), index=None, key=q.name)
            if st.button("Check my answer", disabled=choice is None):
                out = its.check_answer(learner, q, choice)
                st.session_state.answered.append(q)
                st.session_state.last_feedback = out
                st.rerun()
    fb = st.session_state.get("last_feedback")
    if fb:
        (st.success if fb["correct"] else st.warning)(fb["feedback"].replace("\n", "  \n"))

with tab_meal:
    st.subheader("Build your plate")
    st.write("Pick the foods for one meal, then press **Check my meal**. "
             "The tutor reasons over the ontology to see if it is balanced.")
    groups = its.food_groups()
    picked = []
    cols = st.columns(3)
    for i, (g, foods) in enumerate(groups.items()):
        with cols[i % 3]:
            with st.expander(g, expanded=g in ("Mixed dish", "Root, tuber and plantain")):
                for f in foods:
                    if st.checkbox(label(f), key="pick_" + f.name):
                        picked.append(f)
    st.write("**Your plate:** " + (", ".join(label(f) for f in picked) or "nothing yet"))
    if st.button("Check my meal", type="primary", disabled=not picked):
        st.session_state.meal_result = its.analyse_meal(picked)
        its.record_meal_task(learner, st.session_state.meal_result)
    r = st.session_state.get("meal_result")
    if r:
        if r.balanced:
            st.success("Balanced meal! It has every part a balanced meal needs.")
        else:
            st.error("Not balanced yet.")
        c1, c2, c3, c4 = st.columns(4)
        for col, (need, _) in zip((c1, c2, c3, c4), [
                ("energy food (carbohydrate)", 0), ("body-building food (protein)", 0),
                ("fat or oil", 0), ("fruit or vegetable (vitamins and minerals)", 0)]):
            col.metric(need.split(" (")[0].capitalize(), "Missing" if need in r.missing else "Present")
        for need in r.missing:
            st.write(f"**Add {need}:** " + ", ".join(label(f) for f in r.suggestions[need]))
        with st.expander("Why? (see the reasoning)"):
            st.text(its.explain(r))
        if st.button("Explain it to me simply (AI)"):
            st.info(its.llm_explain(r))

with tab_progress:
    st.subheader(f"{learner.learnerName}'s progress")
    done = set(learner.hasMastered)
    st.progress(float(learner.masteryScore or 0), text=f"Overall mastery: {int((learner.masteryScore or 0) * 100)}%")
    for obj in its.objectives():
        status = "mastered" if obj in done else (
            "ready" if all(p in done for p in obj.hasPrerequisite) else "locked")
        st.write(f"{obj.objectiveOrder}. {label(obj)}: {status}")
    right = sum(1 for a in learner.hasAttempt if a.isCorrect)
    st.write(f"Answers: {right} correct out of {len(learner.hasAttempt)}")
    if learner.showsMisconception:
        st.write("**Ideas to review:**")
        for m in learner.showsMisconception:
            st.write("- " + str(m.feedbackText[0]))

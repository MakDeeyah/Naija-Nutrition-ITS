import time
import pytest
from its_engine import NutritionITS, label


@pytest.fixture(scope="module")
def its():
    return NutritionITS()


def test_reasoner_runs(its):
    assert its.reasoner_ok, "HermiT did not run (is Java installed?)"


def test_dish_nutrients_inferred_from_ingredients(its):
    soup = its.find_food("egusiSoup")
    names = {n.name for n in soup.providesNutrient}
    assert {"protein", "fatAndOil", "vitaminA", "iodine"} <= names


def test_food_helps_prevent_deficiency(its):
    soup = its.find_food("egusiSoup")
    assert "kwashiorkor" in {d.name for d in soup.helpsPrevent}


def test_food_class_classification(its):
    o = its.onto
    assert its.find_food("beans") in o.PlantProteinFood.instances()
    assert its.find_food("garri") in o.EnergyGivingFood.instances()
    assert its.find_food("garri") not in o.BodyBuildingFood.instances()


@pytest.mark.parametrize("foods,balanced", [
    (["eba", "egusiSoup"], True),
    (["jollofRice", "friedChicken"], True),
    (["amala", "efoRiro"], True),
    (["ogi", "akara"], False),
    (["garri", "sugar", "groundnut"], False),
    (["boiledYamWithPalmOil"], False),
    (["beansPorridge", "friedPlantain"], False),
    (["whiteRice", "fish", "palmOil", "ugu"], True),
])
def test_meal_classification(its, foods, balanced):
    assert its.analyse_meal(foods).balanced is balanced


def test_missing_parts_and_suggestions(its):
    r = its.analyse_meal(["boiledYamWithPalmOil"])
    assert any("protein" in m for m in r.missing)
    assert any("fruit or vegetable" in m for m in r.missing)
    protein_need = [m for m in r.missing if "protein" in m][0]
    assert r.suggestions[protein_need], "no protein foods suggested"


def test_explanation_mentions_reason(its):
    r = its.analyse_meal(["ogi", "akara"])
    text = its.explain(r)
    assert "not balanced" in text and "fruit or vegetable" in text


def test_python_fallback_matches_reasoner(its):
    for foods in (["eba", "egusiSoup"], ["ogi", "akara"], ["boiledYamWithPalmOil"]):
        with_reasoner = its.analyse_meal(foods)
        its.use_reasoner = False
        try:
            fallback = its.analyse_meal(foods)
        finally:
            its.use_reasoner = True
        assert not fallback.reasoner_used and with_reasoner.reasoner_used
        assert fallback.balanced == with_reasoner.balanced


def test_adaptive_pathway_respects_prerequisites(its):
    ln = its.new_learner("Tunde", 13)
    q = its.next_question(ln)
    assert "LO1" in q.assessesObjective[0].name
    answered = []
    while q is not None and "LO1" in q.assessesObjective[0].name:
        its.check_answer(ln, q, q.correctAnswer)
        answered.append(q)
        q = its.next_question(ln, answered)
    assert "LO2" in q.assessesObjective[0].name


def test_wrong_answer_gives_misconception_feedback(its):
    ln = its.new_learner("Chika", 12)
    q = its.onto.search_one(iri="*#Q1_GarriFoodClass")
    out = its.check_answer(ln, q, "Protein")
    assert not out["correct"]
    assert "energy" in out["feedback"].lower()
    assert ln.showsMisconception


def test_response_time(its):
    start = time.time()
    its.analyse_meal(["eba", "egusiSoup"])
    assert time.time() - start < 5


def test_wrong_question_comes_back(its):
    ln = its.new_learner("Bola", 12)
    q1 = its.next_question(ln)
    its.check_answer(ln, q1, "wrong answer")
    answered = [q1]
    q2 = its.next_question(ln, answered)
    its.check_answer(ln, q2, q2.correctAnswer)
    answered.append(q2)
    assert its.next_question(ln, answered) is q1

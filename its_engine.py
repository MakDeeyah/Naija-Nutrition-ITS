from __future__ import annotations

import os
import itertools
from dataclasses import dataclass, field

from owlready2 import (get_ontology, sync_reasoner,
                       OwlReadyInconsistentOntologyError)

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OWL = os.path.join(HERE, "NaijaNutritionITS.owl")

REQUIREMENTS = [
    ("energy food (carbohydrate)", "Carbohydrate"),
    ("body-building food (protein)", "Protein"),
    ("fat or oil", "FatAndOil"),
    ("fruit or vegetable (vitamins and minerals)", None),
]


def label(entity) -> str:
    return str(entity.label[0]) if entity.label else entity.name


@dataclass
class MealResult:
    foods: list
    balanced: bool
    nutrients: list
    missing: list = field(default_factory=list)
    suggestions: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)
    prevents: list = field(default_factory=list)
    reasoner_used: bool = True


class NutritionITS:
    def __init__(self, owl_path: str = DEFAULT_OWL, use_reasoner: bool = True):
        self.onto = get_ontology("file://" + owl_path.replace("\\", "/")).load()
        self.use_reasoner = use_reasoner
        self._counter = itertools.count(1)
        self.reasoner_ok = self._reason()

    def _reason(self) -> bool:
        if not self.use_reasoner:
            return False
        try:
            with self.onto:
                sync_reasoner(infer_property_values=True, debug=0)
            return True
        except OwlReadyInconsistentOntologyError:
            raise
        except Exception:
            return False

    def _nutrients_of(self, item, seen=None) -> set:
        seen = seen or set()
        if item in seen:
            return set()
        seen.add(item)
        result = set(item.providesNutrient)
        for part in list(getattr(item, "hasIngredient", [])) + list(getattr(item, "containsFood", [])):
            result |= self._nutrients_of(part, seen)
        return result

    def _components(self, item) -> set:
        out = set()
        for part in list(getattr(item, "hasIngredient", [])) + list(getattr(item, "containsFood", [])):
            out.add(part)
            out |= self._components(part)
        return out

    def food_groups(self) -> dict:
        o = self.onto
        groups = {}
        for f in o.Food.instances():
            asserted = [c for c in f.is_a if c in o.Food.descendants() and c is not o.Food
                        and not c.equivalent_to]
            g = label(asserted[0]) if asserted else "Other"
            groups.setdefault(g, []).append(f)
        return {g: sorted(v, key=label) for g, v in sorted(groups.items())}

    def find_food(self, name: str):
        f = self.onto.search_one(iri="*#" + name)
        if f is None or not isinstance(f, self.onto.Food):
            raise KeyError(name)
        return f

    def analyse_meal(self, foods: list, keep: bool = False) -> MealResult:
        o = self.onto
        foods = [self.find_food(f) if isinstance(f, str) else f for f in foods]
        with o:
            meal = o.Meal(f"learnerMeal_{next(self._counter)}")
            meal.containsFood = foods
        reasoned = self._reason()
        if reasoned:
            nutrients = set(meal.providesNutrient)
            balanced = o.BalancedMeal in meal.is_a
        else:
            nutrients = self._nutrients_of(meal)
        comps = self._components(meal) | set(foods)
        has_fv = any(isinstance(c, (o.Fruit, o.Vegetable)) for c in comps)

        def provides(cls_name):
            return any(isinstance(n, getattr(o, cls_name)) for n in nutrients)

        missing = [name for name, cls in REQUIREMENTS
                   if (cls and not provides(cls)) or (cls is None and not has_fv)]
        if not reasoned:
            balanced = not missing
        result = MealResult(foods=foods, balanced=balanced,
                            nutrients=sorted(nutrients, key=label), missing=missing,
                            reasoner_used=reasoned)
        for name, cls in REQUIREMENTS:
            if name in missing:
                result.suggestions[name] = self.suggest(cls, exclude=comps)
        for f in foods:
            for n in sorted(self._nutrients_of(f), key=label):
                result.trace.append((f, n))
        prevents = {d for n in nutrients for d in n.preventsDeficiency
                    if all(c in nutrients for c in d.causedByLackOf)}
        result.prevents = sorted(prevents, key=label)
        if not keep:
            from owlready2 import destroy_entity
            destroy_entity(meal)
        return result

    def suggest(self, cls_name, exclude=(), limit=4) -> list:
        o = self.onto
        if cls_name is None:
            veg = sorted(o.Vegetable.instances(), key=label)
            fruit = sorted(o.Fruit.instances(), key=label)
            pool = [x for pair in itertools.zip_longest(veg, fruit) for x in pair if x]
        else:
            target = getattr(o, cls_name)
            pool = [f for f in o.Food.instances()
                    if any(isinstance(n, target) for n in self._nutrients_of(f))
                    and not isinstance(f, (o.SugarAndSweet, o.SaltAndCondiment))]
            preferred = {"Protein": (o.Legume, o.FishAndSeafood, o.Egg, o.NutAndSeed),
                         "Carbohydrate": (o.StarchyStaple,),
                         "FatAndOil": (o.FatOilFood,)}.get(cls_name, ())
            pool.sort(key=lambda f: (not isinstance(f, preferred), label(f)))
        return [f for f in pool if f not in exclude][:limit]

    def explain(self, r: MealResult) -> str:
        lines = []
        names = ", ".join(label(f) for f in r.foods)
        if r.balanced:
            lines.append(f"Well done! Your meal ({names}) is a balanced meal.")
        else:
            lines.append(f"Your meal ({names}) is not balanced yet.")
            for need in r.missing:
                opts = ", ".join(label(f) for f in r.suggestions.get(need, [])) or "a suitable food"
                lines.append(f"- It has no {need}. Try adding: {opts}.")
        why = {}
        for f, n in r.trace:
            why.setdefault(label(f), []).append(label(n))
        lines.append("Why: " + "; ".join(f"{k} gives {', '.join(v)}" for k, v in why.items()) + ".")
        if r.prevents:
            lines.append("These nutrients help protect against: "
                         + ", ".join(label(d) for d in r.prevents) + ".")
        return "\n".join(lines)

    def llm_explain(self, r: MealResult) -> str:
        facts = self.explain(r)
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            return facts
        try:
            from openai import OpenAI
            client = OpenAI(api_key=key)
            reply = client.chat.completions.create(
                model=os.environ.get("ITS_LLM_MODEL", "gpt-4o-mini"),
                temperature=0.3,
                messages=[
                    {"role": "system", "content":
                     "You are a friendly nutrition tutor for Nigerian junior secondary students. "
                     "Rewrite the FACTS in simple English (max 120 words). Use ONLY the facts given. "
                     "Do not add new foods, numbers or medical advice. End with one short question "
                     "that checks understanding."},
                    {"role": "user", "content": "FACTS:\n" + facts}])
            return reply.choices[0].message.content.strip()
        except Exception as e:
            return facts + f"\n(LLM explanation not available: {type(e).__name__})"

    def objectives(self) -> list:
        return sorted(self.onto.LearningObjective.instances(), key=lambda o: o.objectiveOrder)

    def mastered(self, learner) -> set:
        return set(learner.hasMastered)

    def next_question(self, learner, answered=()):
        done = self.mastered(learner)
        for obj in self.objectives():
            if obj in done:
                continue
            if not all(p in done for p in obj.hasPrerequisite):
                continue
            all_qs = [q for q in self.onto.Question.instances() if obj in q.assessesObjective]
            right = {a.attemptedQuestion for a in learner.hasAttempt if a.isCorrect}
            qs = [q for q in all_qs if q not in answered]
            if not qs:
                qs = [q for q in all_qs if q not in right]
            if qs:
                return sorted(qs, key=lambda q: (q.difficultyLevel or 1, q.name))[0]
        return None

    def check_answer(self, learner, question, answer: str) -> dict:
        o = self.onto
        correct = answer.strip().lower() == (question.correctAnswer or "").strip().lower()
        with o:
            at = o.Attempt(f"attempt_{learner.name}_{next(self._counter)}")
            at.attemptedQuestion = question
            at.isCorrect = correct
            learner.hasAttempt.append(at)
        feedback = []
        if correct:
            feedback.append("Correct!")
        else:
            feedback.append(f"Not quite. The answer is: {question.correctAnswer}.")
            for m in question.targetsMisconception:
                if m not in learner.showsMisconception:
                    learner.showsMisconception.append(m)
                feedback.extend(str(t) for t in m.feedbackText)
            for h in question.hasHint:
                feedback.append("Hint for next time: " + h.hintText)
        self._update_mastery(learner)
        return {"correct": correct, "feedback": "\n".join(feedback)}

    def _update_mastery(self, learner):
        right = {a.attemptedQuestion for a in learner.hasAttempt if a.isCorrect}
        for obj in self.objectives():
            qs = [q for q in self.onto.Question.instances() if obj in q.assessesObjective
                  and not isinstance(q, self.onto.MealBuildingTask)]
            if qs and all(q in right for q in qs) and obj not in learner.hasMastered:
                learner.hasMastered.append(obj)
        objs = self.objectives()
        learner.masteryScore = round(len(set(learner.hasMastered)) / len(objs), 2)

    def record_meal_task(self, learner, result: MealResult):
        lo4 = self.onto.search_one(iri="*#LO4_BuildBalancedMeal")
        if result.balanced and lo4 not in learner.hasMastered and \
                all(p in learner.hasMastered for p in lo4.hasPrerequisite):
            learner.hasMastered.append(lo4)
        self._update_mastery(learner)

    def new_learner(self, name: str, age: int):
        with self.onto:
            ln = self.onto.Learner("learner_" + "".join(ch for ch in name if ch.isalnum())
                                   + f"_{next(self._counter)}")
            ln.learnerName = name
            ln.ageYears = age
            ln.masteryScore = 0.0
        return ln

    def save(self, path: str):
        self.onto.save(file=path, format="rdfxml")

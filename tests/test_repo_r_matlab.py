"""T1-04: R and MATLAB code in the static repository audit (synthetic repositories)."""
from __future__ import annotations

from pathlib import Path

from paperaudit.analysis.repo import audit_repo


def _repo(tmp: Path, files: dict[str, str]) -> Path:
    for name, code in files.items():
        (tmp / name).write_text(code, "utf-8")
    return tmp


def _kinds(found: list) -> list[str]:  # type: ignore[type-arg]
    return [f.observed for f in found]


def test_r_fit_on_test_unseeded_and_literals(tmp_path: Path) -> None:
    code = ("train <- read.csv('a.csv'); test <- read.csv('b.csv')\n"
            "x <- rnorm(100)\n"
            "model <- lm(y ~ x, data = test)\n"
            "barplot(c(93.41, 88.27, 91.05))  # results\n")
    found, cov = audit_repo(_repo(tmp_path, {"analysis.R": code}), "D",
                            ["93.41", "88.27", "91.05"])
    obs = _kinds(found)
    assert any("fitted on data named as the test set" in o for o in obs)
    assert any("without a fixed seed" in o for o in obs)
    assert any("typed as literals" in o for o in obs)
    assert cov["files"] == 1


def test_matlab_seeded_and_clean_fit(tmp_path: Path) -> None:
    code = ("% evaluation script\nrng(42);\nX = randn(100, 3);\n"
            "mdl = fitlm(Xtrain, ytrain);\nyhat = predict(mdl, Xtest);\nplot(yhat);\n")
    found, _ = audit_repo(_repo(tmp_path, {"eval.m": code}), "D", [])
    assert found == []


def test_matlab_fit_on_test_and_objective_c_skipped(tmp_path: Path) -> None:
    code = "% fit\nmdl = fitcsvm(XTest, yTest);\ndisp(mdl);\n"
    objc = "#import <Foundation/Foundation.h>\n@interface Foo : NSObject\n@end\n"
    found, cov = audit_repo(_repo(tmp_path, {"run.m": code, "Foo.m": objc}), "D", [])
    assert any("test set" in f.observed for f in found) and cov["files"] == 1


def test_python_cv_loop_leakage(tmp_path: Path) -> None:
    code = ("from sklearn.model_selection import KFold\n"
            "from sklearn.preprocessing import StandardScaler\n"
            "kf = KFold(5)\n"
            "for tr, te in kf.split(X):\n"
            "    sc = StandardScaler().fit(X)\n"
            "    sel.fit(X[te], y[te])\n"
            "    model.fit(X[tr], y[tr])\n")
    found, _ = audit_repo(_repo(tmp_path, {"cv.py": code}), "D", [])
    obs = [f.observed for f in found]
    assert any("fitted on all data, held-out folds included" in o for o in obs)
    assert any("fitted on the held-out fold (te)" in o for o in obs)
    assert not any("X[tr]" in o for o in obs)


def test_python_clean_cv_loop(tmp_path: Path) -> None:
    code = ("for tr, te in kf.split(X):\n"
            "    sc = StandardScaler().fit(X[tr])\n"
            "    model.fit(sc.transform(X[tr]), y[tr])\n")
    found, _ = audit_repo(_repo(tmp_path, {"cv.py": code}), "D", [])
    assert found == []

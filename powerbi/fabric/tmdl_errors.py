# ==== Any semantic errors in the Desktop model's measures / tables? ====
from sempy_labs.tom import connect_semantic_model
with connect_semantic_model(dataset="zz Desktop TMDL check", readonly=True) as tom:
    bad = []
    for t in tom.model.Tables:
        for m in t.Measures:
            if m.ErrorMessage:
                bad.append(("measure", m.Name, m.ErrorMessage[:200]))
        for c in t.Columns:
            if getattr(c, "ErrorMessage", None):
                bad.append(("column", f"{t.Name}.{c.Name}", c.ErrorMessage[:200]))
        for p in t.Partitions:
            if getattr(p, "ErrorMessage", None):
                bad.append(("partition", t.Name, p.ErrorMessage[:200]))
    print("tables", len(list(tom.model.Tables)), "| relationships", len(list(tom.model.Relationships)),
          "| measures", sum(len(list(t.Measures)) for t in tom.model.Tables))
    print("errors:", bad if bad else "none")

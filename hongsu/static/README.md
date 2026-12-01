# Static data (student.html)

- `question_by_code.json`: one question sentence per error code (`{"R5": "..."}`). Sentences come from 오세준 교수님. Only the professor's example sentence for R5 is in it for the demo (시연용). A code without a sentence shows only the plain message.
- `model_solutions.json`: `{problem_id: [lines...]}`, generated once from `materials/dataset_rv2.xlsx`, sheet `06_LINE_JUDGMENT`, column `기준_풀이` only (never the `wrong일_때` column). One-off script (python3 -I, openpyxl):

      import openpyxl, json, re
      ws = openpyxl.load_workbook('materials/dataset_rv2.xlsx', read_only=True)['06_LINE_JUDGMENT']
      d = {}
      for i, r in enumerate(ws.iter_rows(values_only=True)):
          if i and r[0]: d.setdefault(str(r[0]), []).append((int(r[1]), str(r[2]).strip()))
      out = {k: [t for _, t in sorted(v)] for k, v in d.items()}
      s = json.dumps(out, ensure_ascii=False, indent=1)
      assert not re.search(r'\bR\d+\b|\bJ\d\b', s)
      open('hongsu/static/model_solutions.json', 'w', encoding='utf8').write(s)

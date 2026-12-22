import re
from pathlib import Path

FIXES = [
    (re.compile(r'<kind text="7sus4">suspended-fourth-seventh</kind>'),
     '<kind text="7sus4">dominant</kind>'
     '<degree><degree-value>4</degree-value><degree-alter>0</degree-alter><degree-type>add</degree-type></degree>'
     '<degree><degree-value>3</degree-value><degree-alter>0</degree-alter><degree-type>subtract</degree-type></degree>'),
    (re.compile(r'<kind text="m7b5">minor-seventh</kind>\s*<degree>\s*<degree-value>5</degree-value>\s*'
                r'<degree-alter>-1</degree-alter>\s*<degree-type>add</degree-type>\s*</degree>'),
     '<kind text="m7b5">half-diminished</kind>'),
    (re.compile(r'\s*<(root|bass)-alter>0</(root|bass)-alter>'), ''),
]


def fix(path):
    """Rewrite music21 chord kinds that MusicXML readers misrender into valid MusicXML kinds."""
    path = Path(path)
    text = path.read_text()
    for pattern, good in FIXES:
        text = pattern.sub(good, text)
    path.write_text(text)


def _is_empty(measure, first):
    notes = measure.findall("note")
    marked = measure.find("direction/direction-type/rehearsal") is not None or measure.find("attributes/key") is not None
    return bool(notes) and all(n.find("rest") is not None for n in notes) and (first or not marked)


def multimeasure_rests(path, minimum=2):
    """Collapse runs of empty bars into multi-measure rests, as engraved parts do."""
    import xml.etree.ElementTree as ET
    path = Path(path)
    tree = ET.parse(path)
    for part in tree.getroot().findall("part"):
        measures = part.findall("measure")
        i = 0
        while i < len(measures):
            j = i
            while j < len(measures) and _is_empty(measures[j], j == i):
                j += 1
            if j - i >= minimum:
                for m in measures[i:j]:
                    for h in m.findall("harmony"):
                        m.remove(h)
                attributes = measures[i].find("attributes")
                if attributes is None:
                    attributes = ET.Element("attributes")
                    measures[i].insert(0, attributes)
                style = ET.SubElement(attributes, "measure-style")
                ET.SubElement(style, "multiple-rest").text = str(j - i)
            i = max(j, i + 1)
    tree.write(path, encoding="UTF-8", xml_declaration=True)


def hide_only_part_name(path):
    """A score with one staff needs no instrument name beside every line; the title already says whose part it is.
    The name stays in the file for programs that import it."""
    path = Path(path)
    text = path.read_text()
    if text.count("<score-part ") == 1:
        path.write_text(re.sub(r"<part-(name|abbreviation)>", r'<part-\1 print-object="no">', text))

"""Generador automático de ejercicios de español compatible con ejercicios.json y /load_exercises.

Ejecución:
    python scripts/generate_exercises.py
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
EXERCISES_FILE = ROOT / "ejercicios.json"

RNG = random.Random(2026)


def _make_item(pregunta: str, correct: str, distractors: List[str], explicacion: str) -> Dict:
    unique_distractors = []
    for d in distractors:
        if d != correct and d not in unique_distractors:
            unique_distractors.append(d)
    options = [correct] + unique_distractors[:3]
    RNG.shuffle(options)
    return {
        "pregunta": pregunta,
        "opciones": options,
        "respuesta": options.index(correct),
        "explicacion": explicacion,
    }


def generate_principiante_verbos() -> List[Dict]:
    items: List[Dict] = []
    # (infinitivo, complemento, formas [yo, tú, él/ella, nosotros, ellos])
    present_verbs = [
        ("hablar", "español todos los días", ["hablo", "hablas", "habla", "hablamos", "hablan"]),
        ("estudiar", "para el examen", ["estudio", "estudias", "estudia", "estudiamos", "estudian"]),
        ("trabajar", "en una oficina moderna", ["trabajo", "trabajas", "trabaja", "trabajamos", "trabajan"]),
        ("caminar", "por el parque cada mañana", ["camino", "caminas", "camina", "caminamos", "caminan"]),
        ("cocinar", "una cena deliciosa", ["cocino", "cocinas", "cocina", "cocinamos", "cocinan"]),
        ("escuchar", "música en español", ["escucho", "escuchas", "escucha", "escuchamos", "escuchan"]),
        ("comprar", "fruta fresca en el mercado", ["compro", "compras", "compra", "compramos", "compran"]),
        ("viajar", "a la playa en verano", ["viajo", "viajas", "viaja", "viajamos", "viajan"]),
        ("comer", "ensalada al mediodía", ["como", "comes", "come", "comemos", "comen"]),
        ("beber", "mucha agua durante el día", ["bebo", "bebes", "bebe", "bebemos", "beben"]),
        ("leer", "un libro muy interesante", ["leo", "lees", "lee", "leemos", "leen"]),
        ("aprender", "palabras nuevas cada semana", ["aprendo", "aprendes", "aprende", "aprendemos", "aprenden"]),
        ("correr", "cinco kilómetros los sábados", ["corro", "corres", "corre", "corremos", "corren"]),
        ("vivir", "cerca del centro", ["vivo", "vives", "vive", "vivimos", "viven"]),
        ("escribir", "mensajes a la familia", ["escribo", "escribes", "escribe", "escribimos", "escriben"]),
        ("abrir", "las ventanas por la mañana", ["abro", "abres", "abre", "abrimos", "abren"]),
        ("tener", "muchas ganas de mejorar", ["tengo", "tienes", "tiene", "tenemos", "tienen"]),
        ("hacer", "la tarea después de cenar", ["hago", "haces", "hace", "hacemos", "hacen"]),
        ("ir", "al gimnasio los lunes", ["voy", "vas", "va", "vamos", "van"]),
        ("querer", "visitar Madrid pronto", ["quiero", "quieres", "quiere", "queremos", "quieren"]),
        ("poder", "entender la conversación", ["puedo", "puedes", "puede", "podemos", "pueden"]),
        ("venir", "a clase con puntualidad", ["vengo", "vienes", "viene", "venimos", "vienen"]),
        ("salir", "con amigos los viernes", ["salgo", "sales", "sale", "salimos", "salen"]),
        ("decir", "siempre la verdad", ["digo", "dices", "dice", "decimos", "dicen"]),
    ]
    subjects = [
        ("Yo", 0),
        ("Tú", 1),
        ("Ella", 2),
        ("Nosotros", 3),
        ("Ellos", 4),
    ]
    for inf, comp, forms in present_verbs:
        for subj, idx in subjects:
            correct = forms[idx]
            distractors = [f for i, f in enumerate(forms) if i != idx]
            RNG.shuffle(distractors)
            items.append(
                _make_item(
                    pregunta=f"Completa en presente ({inf}): '{subj} _____ {comp}.'",
                    correct=correct,
                    distractors=distractors[:3],
                    explicacion=f"En presente de indicativo, '{subj.lower()}' con el verbo '{inf}' se conjuga '{correct}'.",
                )
            )
    return items


def generate_principiante_gramatica() -> List[Dict]:
    items: List[Dict] = []
    # Artículos y concordancia
    nouns = [
        ("libro", "el", ["la", "los", "las"], "masculino singular"),
        ("mesa", "la", ["el", "los", "las"], "femenino singular"),
        ("cuadernos", "los", ["las", "el", "la"], "masculino plural"),
        ("ventanas", "las", ["los", "la", "el"], "femenino plural"),
        ("problema", "el", ["la", "los", "las"], "masculino singular (aunque termine en -a)"),
        ("mapa", "el", ["la", "los", "las"], "masculino singular (excepción terminada en -a)"),
        ("mano", "la", ["el", "los", "las"], "femenino singular (excepción terminada en -o)"),
        ("ciudad", "la", ["el", "los", "las"], "femenino singular (terminado en -dad)"),
        ("canción", "la", ["el", "los", "las"], "femenino singular (terminado en -ción)"),
        ("agua", "el", ["la", "los", "las"], "femenino singular que usa 'el' por empezar con 'a' tónica"),
        ("árboles", "los", ["las", "el", "la"], "masculino plural"),
        ("flores", "las", ["los", "la", "el"], "femenino plural"),
        ("día", "el", ["la", "los", "las"], "masculino singular (excepción terminada en -a)"),
        ("noche", "la", ["el", "los", "las"], "femenino singular"),
        ("relojes", "los", ["las", "el", "la"], "masculino plural"),
    ]
    for noun, art, dists, reason in nouns:
        items.append(
            _make_item(
                pregunta=f"Elige el artículo correcto para '{noun}': '_____ {noun}'",
                correct=art,
                distractors=dists,
                explicacion=f"'{noun}' es {reason}, por eso corresponde '{art} {noun}'.",
            )
        )

    # Ser vs Estar
    ser_estar = [
        ("Mi hermana _____ médica en un hospital.", "es", ["está", "son", "están"], "Usamos 'ser' para profesiones."),
        ("Nosotros _____ muy cansados después del viaje.", "estamos", ["somos", "están", "son"], "Usamos 'estar' para estados físicos o emocionales temporales."),
        ("La reunión _____ a las diez de la mañana.", "es", ["está", "son", "están"], "Usamos 'ser' para indicar la hora o cuándo ocurre un evento."),
        ("El museo _____ cerca de la plaza principal.", "está", ["es", "son", "están"], "Usamos 'estar' para ubicación física de lugares o personas."),
        ("Estos zapatos _____ de cuero italiano.", "son", ["están", "es", "está"], "Usamos 'ser' para indicar material u origen."),
        ("¿Cómo _____ tú hoy?", "estás", ["eres", "está", "es"], "Usamos 'estar' para preguntar por el estado de ánimo o salud."),
        ("La sopa _____ demasiado caliente.", "está", ["es", "son", "están"], "Usamos 'estar' para condiciones momentáneas como la temperatura."),
        ("Ellos _____ de Colombia.", "son", ["están", "es", "está"], "Usamos 'ser' para indicar nacionalidad u origen."),
        ("Hoy _____ lunes.", "es", ["está", "son", "están"], "Usamos 'ser' para días de la semana y fechas."),
        ("Las llaves _____ encima de la mesa.", "están", ["son", "está", "es"], "Usamos 'estar' para la ubicación de objetos."),
        ("Tu amigo _____ muy simpático y amable.", "es", ["está", "son", "están"], "Usamos 'ser' para rasgos permanentes de personalidad."),
        ("La puerta _____ abierta ahora mismo.", "está", ["es", "son", "están"], "Usamos 'estar' para el resultado de una acción o estado actual."),
    ]
    for q, c, d, exp in ser_estar:
        items.append(_make_item(f"Completa con ser o estar: '{q}'", c, d, exp))

    return items


def generate_principiante_vocabulario() -> List[Dict]:
    pairs = [
        ("grande", "pequeño", ["alto", "rápido", "largo"]),
        ("rápido", "lento", ["fuerte", "corto", "suave"]),
        ("caliente", "frío", ["seco", "dulce", "duro"]),
        ("feliz", "triste", ["cansado", "tranquilo", "serio"]),
        ("fácil", "difícil", ["simple", "claro", "nuevo"]),
        ("lleno", "vacío", ["abierto", "limpio", "ancho"]),
        ("limpio", "sucio", ["viejo", "oscuro", "frío"]),
        ("temprano", "tarde", ["pronto", "lejos", "siempre"]),
        ("cerca", "lejos", ["arriba", "dentro", "aquí"]),
        ("nuevo", "viejo", ["moderno", "caro", "grande"]),
        ("caro", "barato", ["pobre", "corto", "bajo"]),
        ("claro", "oscuro", ["blanco", "suave", "fino"]),
        ("subir", "bajar", ["entrar", "correr", "saltar"]),
        ("abrir", "cerrar", ["romper", "mover", "tocar"]),
        ("empezar", "terminar", ["seguir", "esperar", "volver"]),
        ("comprar", "vender", ["pagar", "pedir", "buscar"]),
        ("ganar", "perder", ["jugar", "llevar", "traer"]),
        ("entrar", "salir", ["llegar", "quedar", "pasar"]),
        ("encender", "apagar", ["prender", "quemar", "mirar"]),
        ("recordar", "olvidar", ["pensar", "saber", "entender"]),
    ]
    return [
        _make_item(
            pregunta=f"¿Cuál es el antónimo (opuesto) de '{word}'?",
            correct=opp,
            distractors=dists,
            explicacion=f"El opuesto de '{word}' es '{opp}'.",
        )
        for word, opp, dists in pairs
    ]


def generate_intermedio_verbos() -> List[Dict]:
    items: List[Dict] = []
    # Pretérito indefinido
    indef = [
        ("hablar", "Ayer", "con el director", ["hablé", "hablaste", "habló", "hablamos", "hablaron"]),
        ("comer", "Anoche", "en un restaurante nuevo", ["comí", "comiste", "comió", "comimos", "comieron"]),
        ("vivir", "El año pasado", "en otra ciudad", ["viví", "viviste", "vivió", "vivimos", "vivieron"]),
        ("tener", "Ayer", "una reunión importante", ["tuve", "tuviste", "tuvo", "tuvimos", "tuvieron"]),
        ("hacer", "El lunes", "todo el trabajo", ["hice", "hiciste", "hizo", "hicimos", "hicieron"]),
        ("ir", "El domingo", "al concierto", ["fui", "fuiste", "fue", "fuimos", "fueron"]),
        ("poder", "Finalmente", "resolver el problema", ["pude", "pudiste", "pudo", "pudimos", "pudieron"]),
        ("venir", "Ayer", "a visitar a los abuelos", ["vine", "viniste", "vino", "vinimos", "vinieron"]),
        ("decir", "En la entrevista", "toda la verdad", ["dije", "dijiste", "dijo", "dijimos", "dijeron"]),
        ("poner", "Esta mañana", "las cartas sobre el escritorio", ["puse", "pusiste", "puso", "pusimos", "pusieron"]),
        ("saber", "Ayer", "la noticia por la radio", ["supe", "supiste", "supo", "supimos", "supieron"]),
        ("traer", "Para la fiesta", "un pastel casero", ["traje", "trajiste", "trajo", "trajimos", "trajeron"]),
    ]
    subjects = [("yo", 0), ("tú", 1), ("él", 2), ("nosotros", 3), ("ellos", 4)]
    for inf, marker, comp, forms in indef:
        for subj, idx in subjects:
            correct = forms[idx]
            dists = [f for i, f in enumerate(forms) if i != idx]
            RNG.shuffle(dists)
            items.append(
                _make_item(
                    pregunta=f"Completa en pretérito indefinido ({inf}): '{marker}, {subj} _____ {comp}.'",
                    correct=correct,
                    distractors=dists[:3],
                    explicacion=f"El pretérito indefinido de '{inf}' para '{subj}' es '{correct}'.",
                )
            )

    # Futuro simple
    futuro = [
        ("tener", "Mañana", "más tiempo libre", ["tendré", "tendrás", "tendrá", "tendremos", "tendrán"]),
        ("hacer", "La próxima semana", "un viaje corto", ["haré", "harás", "hará", "haremos", "harán"]),
        ("salir", "Esta noche", "a cenar fuera", ["saldré", "saldrás", "saldrá", "saldremos", "saldrán"]),
        ("poder", "Pronto", "hablar con fluidez", ["podré", "podrás", "podrá", "podremos", "podrán"]),
        ("venir", "El sábado", "a la celebración", ["vendré", "vendrás", "vendrá", "vendremos", "vendrán"]),
        ("decir", "Más tarde", "el resultado final", ["diré", "dirás", "dirá", "diremos", "dirán"]),
        ("saber", "Mañana", "la respuesta definitiva", ["sabré", "sabrás", "sabrá", "sabremos", "sabrán"]),
        ("poner", "Después", "todo en orden", ["pondré", "pondrás", "pondrá", "pondremos", "pondrán"]),
    ]
    for inf, marker, comp, forms in futuro:
        for subj, idx in subjects:
            correct = forms[idx]
            dists = [f for i, f in enumerate(forms) if i != idx]
            RNG.shuffle(dists)
            items.append(
                _make_item(
                    pregunta=f"Completa en futuro simple ({inf}): '{marker}, {subj} _____ {comp}.'",
                    correct=correct,
                    distractors=dists[:3],
                    explicacion=f"'{inf}' tiene raíz irregular en futuro: para '{subj}' es '{correct}'.",
                )
            )

    return items


def generate_intermedio_gramatica() -> List[Dict]:
    por_para = [
        ("Este regalo es _____ mi madre.", "para", ["por", "de", "con"], "Usamos 'para' para indicar el destinatario."),
        ("Gracias _____ tu ayuda con la mudanza.", "por", ["para", "a", "en"], "Usamos 'por' para expresar causa o agradecimiento."),
        ("Estudio español _____ trabajar en Latinoamérica.", "para", ["por", "con", "hacia"], "Usamos 'para' para expresar finalidad u objetivo."),
        ("Caminamos _____ el centro histórico toda la tarde.", "por", ["para", "hacia", "hasta"], "Usamos 'por' para movimiento a través de un lugar."),
        ("El informe debe estar listo _____ el viernes.", "para", ["por", "en", "desde"], "Usamos 'para' para fechas límite."),
        ("Pagué veinte euros _____ esta chaqueta.", "por", ["para", "de", "con"], "Usamos 'por' para intercambios y precios."),
        ("Te envié el documento _____ correo electrónico.", "por", ["para", "en", "a"], "Usamos 'por' para medios de comunicación o transporte."),
        ("Salimos _____ Barcelona mañana temprano.", "para", ["por", "desde", "con"], "Usamos 'para' para indicar destino."),
        ("No fuimos a la playa _____ la lluvia.", "por", ["para", "con", "desde"], "Usamos 'por' para expresar causa o motivo."),
        ("_____ mí, esta película es excelente.", "Para", ["Por", "Según", "De"], "Usamos 'para' para introducir una opinión personal."),
        ("Dormí _____ ocho horas seguidas.", "por", ["para", "hasta", "desde"], "Usamos 'por' para expresar duración."),
        ("Trabajo mucho _____ ahorrar dinero.", "para", ["por", "de", "en"], "Usamos 'para' + infinitivo para expresar propósito."),
        ("Cambié mi bicicleta _____ una guitarra.", "por", ["para", "con", "a"], "Usamos 'por' para trueques o intercambios."),
        ("Esta herramienta sirve _____ cortar madera.", "para", ["por", "de", "con"], "Usamos 'para' para indicar la utilidad de un objeto."),
        ("Lo siento, llegué tarde _____ el tráfico.", "por", ["para", "con", "hacia"], "Usamos 'por' para indicar la causa de algo."),
    ]
    return [
        _make_item(f"Elige la preposición correcta: '{q}'", c, d, exp)
        for q, c, d, exp in por_para
    ]


def generate_avanzado_verbos() -> List[Dict]:
    items: List[Dict] = []
    # Presente de subjuntivo
    subj_present = [
        ("hablar", "Espero que", "con calma", ["hable", "hables", "hablemos", "hablen"]),
        ("tener", "Ojalá", "buen viaje", ["tenga", "tengas", "tengamos", "tengan"]),
        ("hacer", "Es necesario que", "el esfuerzo", ["haga", "hagas", "hagamos", "hagan"]),
        ("ser", "Quiero que", "muy felices", ["sea", "seas", "seamos", "sean"]),
        ("ir", "Recomiendo que", "al médico hoy", ["vaya", "vayas", "vayamos", "vayan"]),
        ("poder", "Dudo que", "llegar antes de las ocho", ["pueda", "puedas", "podamos", "puedan"]),
        ("venir", "Me alegra que", "a la cena", ["venga", "vengas", "vengamos", "vengan"]),
        ("saber", "No creo que", "toda la historia", ["sepa", "sepas", "sepamos", "sepan"]),
        ("salir", "Prefiero que", "más temprano", ["salga", "salgas", "salgamos", "salgan"]),
        ("decir", "Te pido que", "lo que piensas", ["diga", "digas", "digamos", "digan"]),
        ("estar", "Ojalá", "listos a tiempo", ["esté", "estés", "estemos", "estén"]),
        ("dar", "Espero que", "una buena explicación", ["dé", "des", "demos", "den"]),
    ]
    subj_pronouns = [("él", 0), ("tú", 1), ("nosotros", 2), ("ellos", 3)]
    for inf, trigger, comp, forms in subj_present:
        for subj, idx in subj_pronouns:
            correct = forms[idx]
            dists = [f for i, f in enumerate(forms) if i != idx]
            items.append(
                _make_item(
                    pregunta=f"Completa en presente de subjuntivo ({inf}): '{trigger} {subj} _____ {comp}.'",
                    correct=correct,
                    distractors=dists,
                    explicacion=f"Tras '{trigger.lower()}', se usa subjuntivo: '{inf}' con '{subj}' es '{correct}'.",
                )
            )

    # Imperfecto de subjuntivo (cláusulas con 'si')
    imp_subj = [
        ("tener", "Si yo _____ más tiempo, aprendería piano.", "tuviera", ["tengo", "tendré", "tenía"]),
        ("ser", "Si ella _____ presidenta, cambiaría la ley.", "fuera", ["es", "será", "era"]),
        ("poder", "Si nosotros _____ viajar hoy, iríamos a Perú.", "pudiéramos", ["podemos", "podremos", "podíamos"]),
        ("saber", "Si ellos _____ la respuesta, te la dirían.", "supieran", ["saben", "sabrán", "sabían"]),
        ("hacer", "Si tú _____ más ejercicio, dormirías mejor.", "hicieras", ["haces", "harás", "hacías"]),
        ("estar", "Si él _____ aquí, nos ayudaría seguro.", "estuviera", ["está", "estará", "estaba"]),
        ("venir", "Ojalá ellos _____ a la inauguración mañana.", "vinieran", ["vienen", "vendrán", "venían"]),
        ("decir", "Me gustaría que tú me _____ la verdad.", "dijeras", ["dices", "dirás", "decías"]),
        ("haber", "Si _____ menos ruido, podría concentrarme.", "hubiera", ["hay", "habrá", "había"]),
        ("querer", "Si vosotros _____ colaborar, seríais bienvenidos.", "quisierais", ["queréis", "querréis", "queríais"]),
    ]
    for inf, q, c, d in imp_subj:
        items.append(
            _make_item(
                pregunta=f"Completa la oración hipotética ({inf}): '{q}'",
                correct=c,
                distractors=d,
                explicacion=f"Las oraciones condicionales hipotéticas con 'si' requieren imperfecto de subjuntivo ('{c}').",
            )
        )

    return items


def generate_avanzado_expresiones() -> List[Dict]:
    idioms = [
        ("tomar el pelo", "burlarse o bromear con alguien", ["cortar el cabello", "enfadarse mucho", "ayudar sin pedir nada"]),
        ("echar una mano", "ayudar a alguien", ["saludar de lejos", "despedirse rápido", "aplaudir fuerte"]),
        ("dar en el clavo", "acertar exactamente en un asunto", ["cometer un error grave", "trabajar con herramientas", "perder la paciencia"]),
        ("estar en las nubes", "estar distraído o desconcentrado", ["viajar en avión", "sentirse muy alto", "tener mucho frío"]),
        ("costar un ojo de la cara", "ser extremadamente caro", ["ser muy peligroso", "doler físicamente", "ser fácil de conseguir"]),
        ("quedarse de piedra", "quedar muy sorprendido o sin reacción", ["dormirse rápido", "ponerse muy fuerte", "sentir mucho peso"]),
        ("tirar la toalla", "rendirse o darse por vencido", ["terminar de bañarse", "limpiar la casa", "empezar un deporte"]),
        ("no tener pelos en la lengua", "hablar con total franqueza y sin rodeos", ["hablar muy despacio", "callarse siempre", "hablar varios idiomas"]),
        ("pan comido", "algo muy fácil de hacer", ["una comida deliciosa", "algo muy barato", "un trabajo agotador"]),
        ("ponerse las pilas", "esforzarse y activarse para hacer algo", ["comprar baterías", "irse a dormir", "enfadarse con todos"]),
        ("meter la pata", "cometer una equivocación o imprudencia", ["caminar muy rápido", "entrar sin permiso", "ganar una carrera"]),
        ("ser uña y carne", "ser amigos inseparables", ["discutir todo el tiempo", "trabajar en lo mismo", "parecerse físicamente"]),
        ("ir al grano", "hablar directamente del asunto principal", ["comprar cereales", "dar muchas vueltas", "esperar pacientemente"]),
        ("llover sobre mojado", "repetirse un problema sobre otro anterior", ["llover durante días", "tener mucha suerte", "empezar desde cero"]),
        ("verle las orejas al lobo", "percibir un peligro muy cercano", ["ir de excursión", "tener buena vista", "asustarse sin motivo"]),
    ]
    return [
        _make_item(
            pregunta=f"¿Qué significa la expresión «{idiom}»?",
            correct=meaning,
            distractors=dists,
            explicacion=f"En español, «{idiom}» significa {meaning}.",
        )
        for idiom, meaning, dists in idioms
    ]


def merge_exercises(existing: Dict, generated: Dict[str, Dict[str, List[Dict]]]) -> tuple[Dict, int]:
    seen_questions = set()
    for cats in existing.values():
        for items in cats.values():
            for item in items:
                seen_questions.add(item["pregunta"].strip().lower())

    added = 0
    for nivel, cats in generated.items():
        existing.setdefault(nivel, {})
        for categoria, items in cats.items():
            existing[nivel].setdefault(categoria, [])
            for item in items:
                key = item["pregunta"].strip().lower()
                if key not in seen_questions:
                    existing[nivel][categoria].append(item)
                    seen_questions.add(key)
                    added += 1
    return existing, added


def main() -> None:
    if EXERCISES_FILE.exists():
        data = json.loads(EXERCISES_FILE.read_text(encoding="utf-8"))
    else:
        data = {}

    generated = {
        "principiante": {
            "verbos": generate_principiante_verbos(),
            "gramática": generate_principiante_gramatica(),
            "vocabulario": generate_principiante_vocabulario(),
        },
        "intermedio": {
            "verbos": generate_intermedio_verbos(),
            "gramática": generate_intermedio_gramatica(),
        },
        "avanzado": {
            "verbos": generate_avanzado_verbos(),
            "expresiones": generate_avanzado_expresiones(),
        },
    }

    merged, added = merge_exercises(data, generated)
    EXERCISES_FILE.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    total = sum(len(v) for cats in merged.values() for v in cats.values())
    print(f"Añadidos: {added} ejercicios nuevos. Total en {EXERCISES_FILE.name}: {total}")
    for lvl, cats in merged.items():
        summary = ", ".join(f"{c}={len(v)}" for c, v in cats.items())
        print(f"  - {lvl}: {summary}")


if __name__ == "__main__":
    main()

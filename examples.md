Title: Markdown Editor — Feature Examples
Author: Afaist
Language: en

This is a **Markdown** document example with various formatting elements,
LaTeX formulas, and other features of the editor.

> 🇷🇺 [Русская версия / Russian version](examples.ru.md)

{# This is a comment, and below is the Table of Contents #}

[TOC]

# Level 1 Heading

---

## Level 2 Heading

### Level 3 Heading

#### Level 4 Heading

---

## Text and Formatting

This is **bold text** and *italic text*.

This is **more bold** and *italic* text.

This is `inline code` in a line.

This is ~~strikethrough text~~.

---

## Blockquotes

Regular blockquote:

> This is a level-1 blockquote example.
> It can span multiple lines.

Blockquote with nested blockquote:

> This is an outer blockquote.
> > And this is a blockquote inside a blockquote.

Blockquote with a list item:

> - Item 1
> - Item 2
> - Item 3

---

## Lists

### Unordered List

- First-level item
- Another item
  - Nested item
    - Deeply nested item
- Last item

### Ordered List

1. First item
2. Second item
3. Third item
    1. Nested item A
    2. Nested item B
4. Fourth item

### Task List

- [x] Create project
- [x] Write code
- [x] Write documentation
- [ ] Publish

---

## Code

### Code Block without Highlighting

```text
Plain text without syntax highlighting
syntax
```

### Code Block with Markdown

```markdown
*Important* this is a formula $a^2$
```

### Code Block with Python Highlighting

```python
def hello(name: str = "World") -> str:
    """A greeting function."""
    return f"Hello, {name}!"


class Calculator:
    def __init__(self):
        self.result = 0

    def add(self, x: float) -> float:
        self.result += x
        return self.result

    def clear(self) -> None:
        self.result = 0


calc = Calculator()
calc.add(10)
calc.add(5)
print(hello())  # Hello, World!
```

### Code Block with JavaScript Highlighting

```javascript
function fibonacci(n) {
    if (n <= 1) return n;
    return fibonacci(n - 1) + fibonacci(n - 2);
}

console.log(fibonacci(10)); // 55
```

### Code Block with Bash Highlighting

```bash
#!/bin/bash

# Install dependencies
pip install -r requirements.txt

# Run the application
python main.py

# Run tests
python -m pytest test_markdown_editor.py -v
```

### Code Block with C Highlighting

```c
int main() {
    print("Hello");
}
```

---

## Links

[Link to Google](https://www.google.com)

[Link with tooltip](https://github.com "GitHub")

Relative link: [README](README.md)

---

## Images

Example image link:

![image](pk.webp)

---

## Tables

### Simple Table

| Name        | Age | City              |
|-------------|-----|-------------------|
| Anna        | 25  | Moscow            |
| Dmitry      | 30  | Saint Petersburg  |
| Elena       | 28  | Kazan             |

### Table with Alignment

| Left     | Center | Right    |
|:---------|:------:|---------:|
| Text 1   | Text 2 | Text 3   |
| Text 4   | Text 5 | Text 6   |

### Table with Code

| Function   | Description       | Example       |
|------------|-------------------|---------------|
| `add(x, y)`| Addition          | `add(2, 3)`   |
| `sub(x, y)`| Subtraction       | `sub(5, 2)`   |
| `mul(x, y)`| Multiplication    | `mul(3, 4)`   |

---

## LaTeX Formulas

### Cyrillic in Formulas

 $$Q_\text{плавления}>0$$

### Inline Formulas

Pythagorean theorem: $a^2 + b^2 = c^2$

Einstein's equation: $E = mc^2$

Euler's identity: $e^{i\pi} + 1 = 0$

Gaussian integral: $\int_{-\infty}^{\infty} e^{-x^2} dx = \sqrt{\pi}$

### Block Formulas

### Equation Roots

$$x_{1,2} = {-b\pm\sqrt{b^2 - 4ac} \over 2a}.$$

### Vector

$$|\vec{A}|=\sqrt{A_x^2 + A_y^2 + A_z^2}.$$(1)

### Quadratic Formula

$$x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}$$

### Matrix

$$T^{\mu\nu}=\begin{pmatrix}
\varepsilon&0&0&0\\
0&\varepsilon/3&0&0\\
0&0&\varepsilon/3&0\\
0&0&0&\varepsilon/3
\end{pmatrix},$$

### Integral

$$P_\omega={n_\omega\over 2}\hbar\omega\,{1+R\over 1-v^2}\int\limits_{-1}^{1}dx\,(x-v)|x-v|,$$

### Riemann Integral:

$$\int_a^b f(x) \, dx = F(b) - F(a)$$

### Taylor Series:

$$e^x = \sum_{n=0}^{\infty} \frac{x^n}{n!} = 1 + x + \frac{x^2}{2!} + \frac{x^3}{3!} + \cdots$$

### Stokes' Theorem:

$$\oint_{\partial \Sigma} \mathbf{F} \cdot d\mathbf{r} = \iint_{\Sigma} (\nabla \times \mathbf{F}) \cdot d\mathbf{S}$$

### Rotation Matrix:

$$R(\theta) = \begin{pmatrix} \cos\theta & -\sin\theta \\ \sin\theta & \cos\theta \end{pmatrix}$$

### 2×2 Matrix Determinant:

$$\det\begin{pmatrix} a & b \\ c & d \end{pmatrix} = a\cdot d - b\cdot c$$

### `ams` Package — Alignment, Matrices, and Systems
Multi-line alignment by `&` symbol, answer box, and piecewise functions:

$$
\begin{align*}
  f(x) &= (x + 2)^2 - 4 \\
       &= x^2 + 4x + 4 - 4 \\
       &= \boxed{x^2 + 4x}
\end{align*}
$$

$$
A = \begin{pmatrix}
  a_{11} & a_{12} \\
  a_{21} & a_{22}
\end{pmatrix}, \qquad

|x| = \begin{cases}
  x, & \text{if } x \geqslant 0 \\
  -x, & \text{if } x < 0
\end{cases}
$$

### `color` Package — Color Accents and Backgrounds
Define custom colors via HEX and use the `dvipsnames` palette:

$$
\definecolor{myblue}{RGB}{30, 114, 178}

\textcolor{red}{a^2} + \textcolor{myblue}{b^2} =
\fcolorbox{ForestGreen}{Apricot}{c+b}
$$

### `cancel` Package — Cancellation and Strikethrough
Simplifying fractions and zeroing terms (`\cancel`, `\bcancel`, `\cancelto`):

$$
\frac{(x - 3)\cancel{(x + 5)}}{\cancel{(x + 5)}(x + 1)} = \frac{x - 3}{x + 1}, \qquad
x + \bcancel{y} - \bcancel{y} = x, \qquad
\cancelto{0}{\lim_{x \to \infty} \frac{1}{x}}
$$

### `physics` Package — Derivatives, Vectors, and Brackets
Compact syntax for mathematical analysis, vector algebra, and quantum mechanics:

$$\require{physics} \dv{f}{x}, \quad \pdv{u}{t},
 \quad \grad \phi, \quad \div \vb{E}, \quad \curl \vb{B}$$

$$
\abs{\frac{a}{b}}, \quad \norm{\vb{v}}, \quad \braket{\psi}{\phi}
$$

## `mhchem` Package — Chemical Formulas and Reactions
Automatic placement of indices, charges, precipitates, and reaction conditions:

$$
\ce{2H2 + O2 -> 2H2O}
$$

$$
\ce{Fe^{2+} + 2OH- -> Fe(OH)2 v}, \qquad \ce{CO2 + C <=>[\text{t°}] 2CO}
$$

## 6. `bbox` Package — CSS-Styled Boxes
Highlight important formulas with configurable padding, border, and background via CSS:

$$
\bbox[8px, border: 2px solid #dc2626; background: #fef2f2]{E = mc^2}
$$

### `mathtools` Package — Extended `ams`
Assignment symbol, labeled arrows, and right-aligned matrices:

$$
f(x) \colon x^2 + 1 \xrightarrow[\text{as } x \to 0]{\text{tends to}} 1, \qquad
\begin{pmatrix}[r]
  -1 & 2 \\
   3 & -4
\end{pmatrix}
$$

### `upgreek` and `boldsymbol` Packages — Typography
Upright Greek letters (for constants like Pi) and bold mathematical symbols:

$$
S = \qquad \boldsymbol{\nabla} \times \boldsymbol{E} = -\frac{\partial \boldsymbol{B}}{\partial t}
$$

### `enclose` Package — Geometric Outlines and Annotations
Ovals, arrows, and strikethroughs inside formulas:

$$
\enclose{circle}[mathcolor="blue"]{x^2} + \enclose{roundedbox}[mathbackground="#e0f2fe"]{2x + 1} = \enclose{updiagonalstrike}{0}
$$
---

## Horizontal Rule

---

## Mixed Example

### Document with Mathematics

## Equation Solution

## Introduction

Consider a quadratic equation of the form:

$$a\cdot x^2 + b\cdot x + c = 0$$

where $a\ne 0$.

## Discriminant

The discriminant is calculated by the formula:

$$D = b^2 - 4ac$$

Depending on the value of $D$:

- If $D > 0$, two distinct roots
- If $D = 0$, one root (double)
- If $D < 0$, no real roots

## Equation Roots

The roots are found by the formula:

$$x_{1,2} = \frac{-b \pm \sqrt{D}}{2a}$$

### Example

For the equation $2x^2 - 5x + 2 = 0$:

- $a = 2$, $b = -5$, $c = 2$
- $D = (-5)^2 - 4 \cdot 2 \cdot 2 = 25 - 16 = 9$
- $x_1 = \frac{5 + 3}{4} = 2$
- $x_2 = \frac{5 - 3}{4} = 0.5$

## Python Solution Code

```python
import math


def solve_quadratic(a, b, c):
    """Solves the quadratic equation ax^2 + bx + c = 0."""
    D = b**2 - 4 * a * c

    if D > 0:
        x1 = (-b + math.sqrt(D)) / (2 * a)
        x2 = (-b - math.sqrt(D)) / (2 * a)
        return x1, x2
    elif D == 0:
        x = -b / (2 * a)
        return x
    else:
        return None  # No real roots


# Example
roots = solve_quadratic(2, -5, 2)
print(f"Roots: {roots}")  # Roots: (2.0, 0.5)
```

## Conclusion

The quadratic equation is one of the fundamental elements of algebra,
used in physics, engineering, and economics.

---

## Notes

> **Tip:** Use keyboard shortcuts to speed up your work:
>
> - `Ctrl + S` — save
> - `Ctrl + F` — find and replace
> - `Ctrl + N` — new file

---

> [!NOTE]
> Useful information that users should know, even when skimming through the content.

> [!TIP]
> A helpful tip on how to do something better or easier.

> [!IMPORTANT]
> Key information necessary for users to achieve their goal.

> [!WARNING]
> Urgent information requiring the user's immediate attention to avoid problems.

> [!CAUTION]
> Indicates risks or negative consequences of certain actions.

---

## Footnotes

Footnotes allow you to add notes and references without breaking the flow of the text.[^1]

Here's an example with a longer footnote that includes multiple paragraphs.[^2]

[^1]: This is a simple footnote reference. It appears at the bottom of the page.
[^2]: This is a more complex footnote with multiple paragraphs.

    The second paragraph can contain various elements like **bold text**, *italics*, or `inline code`.

---

## Definition Lists

Definition lists are great for terms and definitions:

Python
: A high-level, interpreted programming language known for readability.

JavaScript
: A lightweight, interpreted language with first-class functions.
: The primary language for web client-side scripting.

TypeScript
: A typed superset of JavaScript that compiles to plain JavaScript.

---

## Highlight

You can highlight important text using ==double equals== signs.

I need to highlight these ==very important words==.

This ==entire phrase== is highlighted for emphasis.

---

## Subscript and Superscript

Subscript uses `~tilde~` syntax: H~2~O (water), C~6~H~12~O~6~ (glucose).

Superscript uses `^caret^` syntax: X^2^, E=mc^2^.

---

## Abbreviations

Abbreviations are defined at the bottom of the document and wrapped in `<abbr>` tags with tooltips.

The HTML specification is maintained by the W3C.

*[HTML]: Hyper Text Markup Language
*[W3C]: World Wide Web Consortium
*[CSS]: Cascading Style Sheet
*[JS]: JavaScript

---

## Attribute Lists

Add classes, IDs, and attributes to Markdown elements using `{ .class #id }` syntax.

### Headings with Classes

# Main Title {.main-title}

## Section with ID {.section #intro}

### Images with Classes

![Logo](logo.png){ .logo #main-logo }

---

## Admonitions

Admonitions use `!!!` syntax to create styled callout boxes.

!!! note "Note"
    This is a note for important information.

!!! tip "Tip"
    Here's a helpful tip for users.

!!! warning "Warning"
    This is a warning about potential issues.

!!! danger "Danger"
    This is a danger alert for critical information.

!!! info "Info"
    This is informational text.

---

## Meta Data

Meta data is specified at the top of the document before the main content.

    Title: My Document
    Author: John Doe
    Date: 2024-01-01
    Tags: markdown, demo

    This is the main content of the document.

Meta data can include Title, Author, Date, Tags, and any custom fields.

---

## Markdown in HTML

Markdown syntax can be used inside HTML block elements using the `markdown="1"` attribute.

<div markdown="1">

### Markdown inside HTML

This text is **bold** and this is *italic*.

- List item 1
- List item 2
- List item 3

> This is a blockquote inside HTML.

</div>

---

## Line Breaks (nl2br)

When nl2br extension is enabled, single line breaks become `<br>` tags.

Line one
Line two
Line three

This creates line breaks without starting a new paragraph.

---

## Sane Lists

Sane lists require a blank line before each list and prevent lazy list merging.

Text before the list.

- Item 1
- Item 2
- Item 3

Text between lists.

- Item A
- Item B
- Item C

*Document created to demonstrate the capabilities of Markdown Editor (PyQt6)*

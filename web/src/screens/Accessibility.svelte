<!--
  Accessibility: the accessibility statement ADR 0038 requires. It says what
  standard is targeted, what is tested and how, what is known not to
  conform, and how to report a barrier. It claims no legal finding.
-->
<script lang="ts"></script>

<h1 tabindex="-1">Accessibility</h1>

<h2>The standard</h2>
<p>
  This app aims to conform to the Web Content Accessibility Guidelines (WCAG) 2.2 at level AA. It also honours a
  preference for reduced motion, a criterion at level AAA. Conforming to WCAG is not a legal finding under any law, and
  this statement does not claim one.
</p>

<h2>What is tested</h2>
<ul>
  <li>
    Every change is checked automatically. Each screen is scanned with axe-core in two browser engines, Chromium and
    WebKit, in the light and the dark theme, at widths of 320, 768 and 1280 CSS pixels. The same run checks that no
    screen scrolls sideways.
  </li>
  <li>
    A manual checklist covers what a scan cannot: the order of focus with a keyboard, a screen reader, text at 200% and
    with wider spacing, the downloaded briefing, and the app with no connection.
  </li>
</ul>

<h2>Known limits</h2>
<ul>
  <li>
    The manual checklist has been run only in part, on December 15, 2026: the keyboard, and a little of the screen
    reader. Until all of it has been run, this statement rests mostly on the automated checks, which find only part of
    the problems.
  </li>
  <li>
    When a file chosen on "Open a pack" is not a pack, the VoiceOver screen reader did not read the error. This has been
    changed, and the change has not yet been tried with a screen reader.
  </li>
  <li>Voice input is not offered. Everything works by keyboard, touch and screen.</li>
</ul>

<h2>Reporting a barrier</h2>
<p>
  If something in this app stops you from using it, open an issue in the project's source repository. Say which page it
  was on, which device and browser you used, and any assistive technology, such as a screen reader.
</p>

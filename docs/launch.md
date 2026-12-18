# Yoke launch notes

## X

Meet Yoke 💛

I’m building an open-source alternative to OpenAI’s Skydive on Linux with Gemini 4 Live and Gemini Decision 2 from @GoogleDeepMind.

#BuildInPublic

### Reply

Want to try Yoke? Start with the offline sandbox, then tell me which Linux app you’d like it to handle next 👇

https://github.com/rohan-patnaik/Yoke

## LinkedIn

“Put the browser next to my editor. Actually, move the browser to my laptop.”

That’s the kind of correction I want my desktop to understand. So I’m building Yoke 💛, an open-source alternative to OpenAI’s Skydive for Linux on Hyprland.

Gemini 4 Live handles spoken instructions and follow-ups. Gemini Decision 2 powers a separate fast path for a smaller set of visual commands. You choose which windows to share and can review actions before they run.

The part I’m most interested in is how people change their minds halfway through a task. What’s one thing you’d like to ask your desktop to do by voice?

Try the offline sandbox or contribute at https://github.com/rohan-patnaik/Yoke

#OpenSource #Linux #Gemini

## Recording a fresh run

Use a clean numbered workspace and only disposable content. Start the recorder on the chosen display and microphone, then run `./yoke --rehearse --continuous`. Start Speak and give your own instructions for the Atlas and Notebook windows. Choose a new task based on what is visible, change the request mid-task, check the result and stop listening. The local voice interruption option needs Vosk. Keep the original time scale, including failures and corrections. Inspect the capture for private information before sharing. This is a recording checklist, not a claim that the run succeeded.

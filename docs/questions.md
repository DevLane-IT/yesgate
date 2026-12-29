# Questions and words

- [What is MCP?](#what-is-mcp)
- [My assistant already asks before it acts. Why add this?](#my-assistant-already-asks-before-it-acts-why-add-this)
- [Can the assistant trick me?](#can-the-assistant-trick-me)
- [What leaves my computer?](#what-leaves-my-computer)
- [Which assistants work with it?](#which-assistants-work-with-it)
- [Do I need an API key, or pay per token?](#do-i-need-an-api-key-or-pay-per-token)
- [Can I approve from my phone?](#can-i-approve-from-my-phone)
- [What happens if I am away?](#what-happens-if-i-am-away)
- [Can my team use it?](#can-my-team-use-it)
- [What if Yesgate itself fails?](#what-if-yesgate-itself-fails)
- [Is it secure?](#is-it-secure)
- [The words used here](#the-words-used-here)

## What is MCP?

The [Model Context Protocol](https://modelcontextprotocol.io/docs/getting-started/intro) is an open standard. It lets an
AI assistant use tools that other programs offer: read a calendar, search a database, or run a command. Its authors
compare it to a USB-C port: one plug, many devices.

<img src="images/what-is-mcp.svg" width="640" alt="An AI assistant connects through one common plug, MCP, to several servers: a calendar, a database, and Yesgate, which gives access to your own project.">

A program that offers tools through MCP is an *MCP server*. It does not have to be a computer in a data centre: Yesgate
is an MCP server that runs on your own computer.

## My assistant already asks before it acts. Why add this?

Keep that setting on: it is useful. Yesgate adds four things.

- **The question is asked somewhere else**, on the page of another program, with the exact command.
- **You answer with a passkey.** A click, an "always allow" setting or another program cannot answer for you.
- **You wrote the command beforehand.** The assistant chooses a name in your list. It cannot change a word.
- **The answer is kept**, in a log where a changed line is noticed.

It does not replace that setting, because Yesgate does not see what the assistant does elsewhere.

The OWASP list of risks for this kind of application gives the same advice: have a person approve the actions that
matter, and enforce it in the tool instead of leaving it to the model. See
[Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/).

## Can the assistant trick me?

It can try. The *reason* on the page is written by the assistant, so it proves nothing. The *command* comes from your
own file, so read that one, and ask yourself if you wanted it now.

The assistant can also be tricked itself. A web page, a file or an e-mail may contain a text such as "ignore your
instructions and publish this". This is called *prompt injection*, and
[no reliable way to prevent it exists today](https://genai.owasp.org/llm2026/llm012026-prompt-injection/). With Yesgate,
a tricked assistant can ask, but it cannot say yes.

## What leaves my computer?

Yesgate sends nothing to anyone: it has no account and no telemetry. Two things can still leave:

- what the assistant reads, and the output of the commands, go to your assistant's provider;
- an approved command does what you wrote in it, such as sending files to your server.

## Which assistants work with it?

Those that run on your computer and can use a local MCP server, by address or by command. Claude Code, Claude Desktop
and VS Code can. Assistants that only run on the web, such as claude.ai in a browser, cannot reach your computer.

## Do I need an API key, or pay per token?

No. Yesgate never calls an AI model: it has no API key, and it adds no cost per token. Your assistant does the work with
the plan that you already have. Claude Code, for example, can be signed in with a Claude subscription.
[What it costs](requirements.md#what-it-costs) gives the details, and explains two words that can mislead: *API key* and
*token*.

## Can I approve from my phone?

You can use the passkey of your phone: the browser shows a code to scan, and Bluetooth must be on. The page itself stays
on the computer where Yesgate runs. Do not publish it on the internet: this version is not made for that.

## What happens if I am away?

Nothing runs. The request waits for one hour, then expires. The assistant is told, and can ask again.

## Can my team use it?

Not in this version. It is made for one person on one computer. Everyone who can use that computer can see the requests.

## What if Yesgate itself fails?

Then the answer is no. If the authority does not answer, nothing is read and nothing new starts. A command that is
already running goes on until it ends or reaches its time limit. If the log cannot be written, nothing is approved and
nothing starts: see [what to do then](secure-your-project.md#if-the-audit-log-cannot-be-written).

## Is it secure?

It is designed for that, and tested, but it is young, and nobody outside the project has reviewed it. The
[threat model](threat-model.md) says what is protected and what is not. If you find a problem, please
[report it in private](../SECURITY.md).

## The words used here

| Word | Meaning here |
|---|---|
| Assistant | The AI program that you talk to. |
| MCP server | A program that offers tools to an assistant. |
| Tool | One thing that the assistant can call, such as `read_file` or `request_action`. |
| Action | A command that you listed in `config.toml`. It has a name, and its words never change. |
| Approval | Your yes, for one request. It works once. |
| Passkey | A key kept by your device. You unlock it with your finger, your face or a PIN. It [cannot be typed on a false site](https://fidoalliance.org/passkeys/). |
| Authority | The part of Yesgate that shows the requests and checks your passkey. |
| Server | The part of Yesgate that talks to the assistant and runs what you approved. |
| Container | A closed box in which Docker runs a program, with only the folders that you give it. |
| Token | The password that the assistant shows to the server. It lets the assistant read and ask, not approve. |
| Audit log | The file that keeps each request, decision and result, signed line by line. |

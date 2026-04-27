# CallCover — Knowledge Base v1

This is the source of truth Maya queries during calls. Keep it tight, factual, and tradie-friendly.

---

## What we do

CallCover is an AI voice receptionist for Australian emergency plumbers. Maya picks up every call, captures the job details (or qualifies the caller for a sales conversation), and texts you the details. She replaces voicemail and missed calls.

She's not a chatbot. She's a phone-first AI that sounds human, books real jobs into your calendar, and works 24/7.

---

## Pricing

**CallCover Pro — $300 per week.** Billed weekly through Stripe. No lock-in. Cancel any week, prorated.

**Setup fee — $300 one-time.** Covers AU number provisioning, voice tuning, postcode and service area configuration, and test calls before going live.

**What's included:**
- 24/7 full call coverage
- AU phone number (or use your existing one with call forwarding)
- SMS notifications for every captured job
- Lead and call log dashboard
- Call recordings and transcripts
- Unlimited service updates (postcodes, hours, callout fees)
- Up to 250 calls/month included; $2 per call over

---

## ROI math

The line: **"$300 a week. One captured callout pays for it."**

- Average plumbing emergency callout: $400–800 (callout fee + first hour)
- Typical missed calls/month for a busy plumbing shop: 30–60
- At ~35% capture rate → 10–20 recovered jobs per month
- That's $4,000–$16,000 in recovered revenue vs $1,200–$1,300 in fees
- Net ROI: 3–10× return

If you're missing fewer than 10 calls per month, you're probably not the right fit yet.

---

## Voice quality

Maya runs on premium voice models (ElevenLabs Turbo) and GPT-4.1 reasoning. The whole point of the call you're on right now is so you can hear it for yourself — if it sounds robotic, you wouldn't buy. We agree.

We don't cheap out on voice or model because the bot only sells when it sounds real.

---

## Setup time

Onboarding takes 20 minutes:
- 5 min — your phone forwards to your CallCover number
- 10 min — we configure your business name, postcodes, callout fee, trade types
- 5 min — test call to verify everything works

You're live the same day.

---

## Objections we hear

### "$300 a week is a lot"
It's a job a week. If we're not capturing at least one job a week for you, you're not the right fit and we'll part ways. No lock-in.

### "Why weekly billing?"
Same way you pay subbies. Matches cashflow. One job covers the week.

### "Will it sound robotic?"
You're talking to it now. Tell me how it sounds.

### "What if it gets something wrong?"
Every call is logged with a full transcript and recording. You get an SMS for every job with all the details. Worst case you call the customer back and clarify.

### "I don't want a new app to learn"
There's no app. We text you. Lead log is a Google Sheet you bookmark — that's it.

### "What about my existing customers calling?"
Default is full 24/7 coverage. If you'd prefer Maya only kicks in after-hours or when you can't pick up, that's a different setup we can configure.

### "Does it know my service area?"
Yes — you give us postcodes during onboarding. Anything outside your area, Maya politely declines and takes a message.

### "Will it quote prices?"
No. Maya tells callers your standard callout fee but never quotes the actual job — your tech does that on-site.

### "Do you handle gas / hot water / specialty work?"
Yes — you tell us during onboarding what trades you cover. Maya only books jobs in those categories.

### "Can my customers tell it's AI?"
She discloses upfront ("Hi, I'm Maya, an AI receptionist for [your business]"). Customers appreciate the honesty. We've found people are happier knowing than being deceived.

### "How fast does it actually answer?"
Under 1 second after the first ring. No hold music, no menu, just answers and starts the conversation.

### "What if I want to cancel?"
No lock-in. Cancel any week, prorated. We'll port your number out or hand it back to you.

### "Where is my data stored? Is it in Australia?"
Call recordings and transcripts are processed on US infrastructure (Vapi, Google Cloud). Lead data is in your Google Sheet. We comply with the Australian Privacy Principles and recordings are deleted on request. AU-hosted data residency is on our roadmap for our enterprise tier — let Vyas know during the demo if it's a hard requirement and we'll talk through options.

### "Can my customers reply to your SMS?"
SMS comes from a shared sender number, so direct replies route to our system. We forward any non-trivial replies to you within an hour. For our Pro tier we can register your business name as the sender ID — talk to Vyas if you want this.

---

## What trades we cover

Currently focused on **emergency plumbing in NSW + VIC**. We also support electrical and HVAC for tradies who already operate in those categories. We are not the right fit for retail, restaurants, healthcare, or law firms.

---

## What's NOT included

- Dispatch or job-management software (we send SMS; you slot it into ServiceM8/Tradify/whatever you already use)
- Outbound calling (inbound only for v1)
- CRM functionality beyond lead capture
- Multi-language support (English only)

These may come in future versions.

---

## Frequently asked questions

**Q: Is my customer's data safe?**
A: Yes. Calls are encrypted in transit. Recordings stored on Vapi's infrastructure (AWS). We don't sell or share data.

**Q: How do you handle privacy?**
A: We comply with the Australian Privacy Principles. Recordings deleted on request. Privacy policy available at callcover.com.au/privacy.

**Q: What happens if Maya breaks?**
A: Calls fall back to voicemail (you get an email recording). We monitor uptime; in 6 months of testing, no missed calls due to system failures.

**Q: Can I have my own custom greeting?**
A: Yes. During onboarding we customise the greeting with your business name. After launch, you can request changes anytime.

**Q: What's the contract?**
A: Weekly billing, no lock-in, cancel anytime. We earn it every week.

---

## Sales call: what to expect

When you book a discovery call, here's what happens:
1. Vyas calls you at the scheduled time
2. He shows you Maya configured for your business name and service area (live)
3. You ask questions, see the dashboard, hear sample calls
4. If it's a fit, $300 setup fee + first week's $300, then go live within 48 hours
5. If not, we part friends.

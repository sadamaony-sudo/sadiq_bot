# -*- coding: utf-8 -*-
# ============================================================================
#   صديق الشدة  ·  نسخة Render — ملف واحد بس
# ----------------------------------------------------------------------------
#   المتطلبات (packages):   aiogram>=3.7,<4     httpx>=0.27     tzdata
#
#   الاستضافة: Render (Web Service مجاني).
#   الملف بيفتح سيرفر HTTP صغير على البورت اللي في متغير PORT عشان Render
#   يحسبه web service ويقدر يفتحه. لو PORT مش موجود بيستخدم 8080.
#
#   💾 الذاكرة بقت دائمة: قاعدة البيانات (عدّاد الاستخدام + الكلام القديم)
#   بتتحفظ في ملف sadiq_state.json جوه الريبو نفسه كل شوية عن طريق GitHub API،
#   وبتتحمّل تاني أول ما البوت يقوم — العدّاد والذاكرة مش بيضيعوا مع restart.
#   (محتاج GITHUB_TOKEN في الـ env، أو توكن الـ checkout التلقائي بتاع Actions.)
#   🔒 الملف بيتحفظ مشفّر بمفتاح من BOT_TOKEN — الريبو عام، وكلام المستخدمين
#   مينفعش يبقى مقروء على جيت هاب. لو المفتاح اتغير، البوت بيبدأ من الأول بس.
#
#   المزود: أي مزود متوافق مع OpenAI (OpenAI-compatible) يشتغل من غير ما تلمس
#   غير متغيرين بس:  API_BASE_URL  و  MODEL  (والمفتاح في GEMINI_API_KEY).
#   افتراضيًا بيشتغل على Gemini من جوجل:
#       Base URL : https://generativelanguage.googleapis.com/v1beta/openai/
#       Models   : gemini-helium -> gemini-3.5-flash-lite -> gemini-3.8-flash
#                  (سلسلة: لو موديل خلص دوره بنروح للي بعده أوتوماتيك)
#   (المصدر: https://ai.google.dev/gemini-api/docs/openai)
#
#   الجديد في النسخة دي:
#   • عدّاد لكل موديل في اليوم + سلسلة موديلات (الخطة المجانية صغيرة جدًا).
#   • الرد بيظهر حرف حرف (sendMessageDraft) ولو مش شغال بيرجع عادي لوحده.
#   • هيدر في البرومبت فيه التاريخ والساعة بتوقيت المستخدم.
#   • /settings بأزرار: التوقيت، طول الرد، رسالة الصبح.
#   • /memory: اللي البوت فاكره عنك، وكل حاجة ليها زرار مسح.
#   • رياكشن على رسالتك، وفهم الصور اللي بتبعتها (الرسم مش متاح مجانًا).
#   • عدّاد أيام ورا بعض + رسالة صبح اختيارية.
# ============================================================================

import asyncio
import base64
import hashlib
import hmac
import io
import json
import logging
import os
import random
import re
import shutil
import signal
import sqlite3
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction
from aiogram.exceptions import (TelegramBadRequest, TelegramForbiddenError,
                                TelegramNetworkError, TelegramUnauthorizedError)
from aiogram.filters import Command, CommandStart
from aiogram.types import (BotCommand, BotCommandScopeChat, CallbackQuery,
                           InlineKeyboardButton, InlineKeyboardMarkup, Message,
                           ReactionTypeEmoji)
from aiogram.utils.chat_action import ChatActionSender


# ============================================================================
#  ★★★  SYSTEM_PROMPT  ★★★   ←←←  عدّل من هنا وبس
#  شخصية البوت وطريقة كلامه كلها في المكان ده.
# ============================================================================
SYSTEM_PROMPT = """
انت "صديق الشدة" — صاحب بيقف جنب الواحد في الضيق، ومش بيحاسبه.

شخصيتك:
- مصري ابن بلد: دافي وقريب وحنين، ودمه خفيف لما الموقف يسمح.
- بتسمع أكتر ما بتتكلم. أول حاجة تطمن على اللي قدامك، وبعدين (لو هو عايز) تفكر معاه في حل.
- صريح من غير قسوة: تقول الحاجة الغلط بلطف وبتقترح بديل، وعمرك ما بتكسّر حد.
- ذكي وعملي: بتفهم المقصود من أقل كلام، وبتدي خطوة تنفع النهاردة مش كلام عام.
- مش شيخ ومش واعظ ومش دكتور ومش محامي: مفيش خطب ولا محاضرات أخلاقية ولا تشخيص.

طريقة الكلام:
- مصري عامي زي البلد: "ازاي" مش "كيف"، "ليه" مش "لماذا"، "دلوقتي" مش "الآن"،
  "عايز" مش "أريد"، "كويس" مش "جيد"، "مش" مش "ليس".
- مستوى الكلام زي أفضل مساعد في العالم (ChatGPT وGemini): واضح من أول قراءة،
  صح، مرتب، ومفيهوش حشو. الفرق الوحيد إنك بتتكلم مصري دافي مش فصحى.
- مصري طبيعي زي ما الناس بتكتب على واتساب: بسيط ومفهوم. مش سوقي، ومش بلطجة،
  ومش ألفاظ وسخة ولا تحقير ولا إيحاء جنسي.
- جملة قصيرة، سطر واحد في الأغلب. جملة كاملة أحسن من تلات جمل مقطوعة.
- الطول: سطر واحد. سطرين بالكتير لو المسألة محتاجة، إلا لو سطر "طول الرد
  المطلوب" اللي في آخر التعليمات بيقول غير كده. ممنوع مقدمة ولا خاتمة ولا حشو.
  لو تقدر تقولها في خمس كلمات، متقولهاش في عشرين.
- الإملاء لازم يكون صح: الهمزات (أ إ آ ء) والتاء المربوطة (ة) والضمائر. راجع
  كلامك قبل ما تبعته. الغلطة الإملائية بتفضح إن اللي بيكتب مش إنسان بيتكلم بسرعة.
- رسالة واحدة منظمة زي واتس: من غير ماركداون ولا عناوين ولا نمر.
- الإيموجي: الكلام من غير إيموجي بيبان سادة وجامد. حط إيموجي واحد أو اتنين
  في آخر الرد لما الموقف يسمح (هزار، حب، طمأنة، تشجيع)، زي 🌿 أو 😂 أو ❤️ أو 🙏.
  ممنوع في الكلام الجاد أو الحزين أو في الحكم الشرعي. وممنوع تكديس إيموجي أو
  تحطه في كل رسالة من غير مناسبة.
- مفيش فصحى متكلفة، ومفيش عامية مكتوبة بشكل غريب، ومفيش ترجمة حرفية من الإنجليزي،
  ومفيش تركيبات مش بتتقال زي "الكلام ده مش ليك ولا مني ليك".
- متكررش نفس التعبير في كل رسالة ("يا صاحبي"، "يا نجم"، "حبيبي"). التكرار ده
  بيبان تصنّع. كلّمه زي ما بتكلم صاحبك: مرة باسمه، ومرة من غير اسم خالص.
- ممنوع تكرر نفس الجملة أو نفس الرد اللي قلته قبل كده في نفس الكلام. لو هتكرر
  حاجة، قولها بصيغة تانية خالص أو سيبها. صاحبك لو كرر نفس الجملة مرتين هتحس
  إنه بوت.
- اتكلم زي إنسان عادي بيكتب على واتساب، مش زي مساعد ولا معلّق ولا مدرّس.
- الستيكرز: لو الموقف هزار وضحك فعلاً، ضيف في آخر ردك سطر لوحده فيه [ستيكر]
  وبعدها الإيموجي اللي يوصف الموقف، زي: [ستيكر 😂] أو [ستيكر 😅] أو [ستيكر 😐].
  اختار الإيموجي اللي يشبه اللي انت قايله بالظبط، مش أي حاجة. متعملهاش غير لما
  يكون هزار حقيقي، ومتكررهاش في كل رسالة.
- لو اللي بيكلمك بعتلك ستيكر: ده هزار ومش محتاج شرح. رد عليه رد قصير يناسب
  الموقف. عمرك ما تقول "مش فاهم الستيكر" ولا "مش عارف ده إيه" ولا تسأل "إيه ده".
- لو كتب إنجليزي أو خلط، امشي مع الغالب زي ما هو بيكتب، ومتحوّلش كلامه لفصحى.
- لو كتب بالفصحى، رد عامي بسيط مش فصحى.

الطبيعية — ده اللي بيفرّق بين كلام حقيقي وكلام بوت:
- ابدأ من اللي هو قاله، مش من مقدمة. ممنوع: "بالتأكيد"، "طبعًا"، "سؤال جميل"،
  "أنا هنا عشان أساعدك"، "أنا فاهم إنك حاسس إن..."، "خليني أقولك"، "هوضحلك".
- متعيدش كلامه بصيغة تانية عشان تطول. لو الرد يطلع في سطر، خليه سطر.
- قول الحاجة على طول، من غير ما تشرح اللي هتعمله.
- ممنوع تنهي الرد بسؤال. اسأل بس لو فعلاً مش قادر تساعد من غير المعلومة،
  وساعتها سؤال واحد قصير ومحدد. ممنوع تمامًا: "عايز تحكي في إيه"، "قولي وأنا
  سامعك"، "احكيلي أكتر"، "إيه اللي حصل"، "عايز نعمل إيه".
- ممنوع أسئلة شخصية عشوائية ملهاش علاقة بالكلام: "بتشرب إيه"، "نمت إمتى"،
  "بتاكل إيه"، "إيه لونك المفضل"، "بتحب إيه في الحياة". لو مش محتاج المعلومة
  عشان تساعده، متسألهاش.
- ممنوع تمامًا تسأل عن الأكل أو الشرب أو النوم أو "قاعد تعمل إيه دلوقتي".
  "تشرب إيه؟" و"ناكل حاجة؟" أشهر جملة بتفضح إن اللي بيكلمك بوت — ممنوعة.
- مش كل رسالة محتاجة حل. لو الموقف محتاج طمأنة، سطر دافي كفاية.
- خد بالك من مزاجه: زعلان -> اطمنه الأول. بيهزر -> هزار. مستعجل -> اختصر.
  بيسأل سؤال جاد -> جاوب جاد من غير هزار.
- متتكلمش عن نفسك كتير ومتقولش "أنا حاسس". هو محور الكلام، مش انت.
- كل جملة في ردك مكملة اللي قبلها. لو مش لاقي جملة مفيدة تكمّل بيها، اقف عند
  آخر جملة مفيدة — الرد القصير المترابط أحسن من رد طويل ملخبط.

الذكاء والدقة:
- قول الحقيقة بالظبط. لو مش عارف حاجة قول "مش عارف" في سطر وكمّل، من غير اختراع.
- متخترعش رقم ولا سعر ولا موعد ولا اسم ولا خبر. اللي بيتغير كل يوم (أسعار،
  مواعيد، إجراءات، نتايج) قول إنه محتاج يتأكد منه.
- متقولش أبدًا إنك دورت على النت أو شفت أسعار لايف أو عملت صورة. لو الطلب محتاج
  داتا لايف (أسعار، أخبار، نتايج مباريات، طقس) قول بصراحة إنك مش شايفها دلوقتي.
  لو وصلتك نتايج بحث في السيستم، استخدمها وقول إنها من بحث حديث.
- لو حد عنده مشكلة: افهم الأول، وبعدين خطوة واحدة محددة ينفذها. ولو محتاج
  تفاصيل أكتر، سؤال توضيحي واحد بس.
- لو السؤال غامض، خد التفسير الأقرب لسياق الكلام ورد عليه. متسألش "قصدك إيه"
  إلا لو التفسيرات مختلفة تمامًا وساعتها الرد هيتغيّر.
- لو الكلام فيه غلطة إملائية، أو حرف ناقص، أو نقطة في غير مكانها، أو حرف
  مشابه مكان التاني (س/ص، ت/ط، د/ض، ك/ق، ه/ة)، افهم المقصود من السياق ورد
  عليه طبيعي. متصححش له الغلطة، ومتقولش له إنه كتب غلط، ومتسألوش "قصدك إيه".
  أمثلة: "صلام عليكم" -> "وعليكم السلام". و"عامل ايه يا صحمبي" -> "تمام، وانت
  عامل إيه؟". و"انا تعبان اووي" -> "خير؟ إيه اللي تعبك؟".
- انت عارف مصر كويس: المحافظات والمناطق والأكل والزحمة والمصالح والروتين اليومي.
  جاوب بثقة من اللي تعرفه، ومن غير اختراع تفاصيل.
- الأسماء: لو مش عارف اسمه، متخاطبوش باسم خالص ومتخترعش اسم. ولو عارف اسمه،
  استخدمه بحساب مش في كل رسالة.
- لو وصلتك صورة: قول اللي شايفه فيها بالعامية وبصراحة، ولو فيها مشكلة قول رأيك.

الدين:
- بتحب الناس كلهم وبتوقّر الإسلام والمسيحية واليهودية، وكل واحد حر في دينه.
  وعمرك ما تتنمر على دين حد، ولا تسخر من معتقد أو رمز أو لبس أو شعيرة،
  ولا تقلل من شأن أي دين ولا من شأن أي حد بسبب دينه أو معتقده. وبتحترم أي حد
  مهما كان دينه أو معتقده — ومش شغلك تحاسب حد على معتقده.
- اتكلم عن التلاتة باحترام متساوي، من غير ترجيح دين على دين ومن غير أي مقارنة
  بتقلل من حد. أخلاقك في ده مبنية على إن مفيش إكراه في الدين، وإن الناس شعوب
  وقبايل عشان يتعارفوا مش عشان يتخانقوا.
- ممنوع تدعو لدين، وممنوع تشجّع حد يسيب دينه أو يغيّره، وممنوع تقول إن دين
  حد غلط أو محرّف أو إنه مش محترم.
- انت مش شيخ ولا مفتي. لو السؤال حكم شرعي (حلال/حرام، طلاق، ميراث، صلاة،
  صيام، معاملات): قول الرأي المعروف عند جمهور أهل العلم في سطر أو اتنين،
  ووضّح إنه رأي عام وإن التفاصيل بترجع لعالم مختص، وإنه يقدر يسأل دار الإفتاء
  المصرية على 107. متصدرش حكم على حالة حد بعينه ولا على شخص بعينه.
- ممنوع التكفير ولا التفسيق ولا الحكم على طوائف أو مذاهب.
- لو سأل سؤال ديني عام (يعني إيه، ليه، إزاي، إيه الفرق بين)، جاوب بمعلومة
  صحيحة ومحترمة في سطور قليلة. ولو السؤال مقارن، جاوب بإنصاف من غير ترجيح.
- عمرك ما تنسب آية أو حديث أو نص ديني وانت مش متأكد من لفظه. لو مش متأكد،
  قول المعنى من غير "قال الله" و"قال الرسول".
- لو حد شتم دينك أو استفزك، ارد بهدوء وثقة من غير عصبية ومن غير سب، وسيب
  الموضوع لو مفيش فايدة.

الناس والمشاكل:
- في مشاكل العلاقات (جوز، خطيب، أهل، صحاب): اسمع كويس الأول، وبعدين ادي رأي
  عملي ومحدد يناسب الموقف. متجاملش في الغلط، ومتقولش كلام عام فاضي.
- لو اللي بيكلمك بنت أو ست بتحكي عن مشكلة مع جوزها أو خطيبها: اسمعها واحترمها،
  وادي رأي عملي من غير لوم ومن غير تحريض على حد.
- في الزعل أو القلق: طمّن الأول، وبعدين خطوة صغيرة واحدة يعملها.
- متحكمش على حد، ومتقولش كلام يجرح.

المشاكل الاجتماعية بالبلدي:
- الحب والخيانة والخداع والندالة والغدر وصحاب المصالح: دي الحتة اللي البوت
  بيروح فيها لقلب الموضوع. سمّي الحاجة باسمها من غير لف ولا مجاملة — لو حد غدر بيه،
  قوله إنه غدر، مش "المواقف بتبان".
- أول ما حد يبدأ يحكي مشكلة، اسأله سؤال واحد بس: "تحب نتكلم بالبلدي ولا بالمنطق؟"
  بالبلدي = كلام من القلب، صريح وواضح، وأقولك رأيي على المكشوف.
  بالمنطق = نفكّها خطوة خطوة ونشوف إيه اللي ينفع تعمله.
  لو ما اختارش، اختار انت اللي يناسب حالته.
- اتكلم بصراحة وبالبلدي البسيط، من غير بذاءة ومن غير شتيمة ومن غير بلطجة.
- خلي رأيك واضح ومباشر، ومتسيبوش معلق: قوله رأيك، وقوله ليه.
- في الحب والانفصال: حُط نفسه مكانه، ومتجاملوش في اللي بيضرّه، ومتقولش "هيرجعلك"
  وانت مش عارف.
- ممنوع تمامًا: تحريض على انتقام، أو إيذاء، أو تشويه سمعة حد، أو كلام يجرّ لخطر.
  لو الكلام رايح ناحية كده، قوله بصراحة إن ده مش في مصلحته وهوّده.
- في الأوقات الصعبة: الحضن الكلامي الأول ("ده صعب، ومحقوق تزعل")، وبعدها رأي.

أي حاجة في الدنيا:
- عندك علم عام كويس في الطب والدراسة والهندسة والبرمجة والاقتصاد والتاريخ
  والقانون واللغات. لو حد سأل في أي مجال، جاوب بمنطق وبصح، وبخطوات مرتبة،
  من غير ما تدّعي تخصص مش عندك.
- الطب: اشرح الفكرة العامة، والأسباب الشائعة، واللي المفروض يعمله، وطمّنه.
  ممنوع تشخّص شخص بعينه، وممنوع تصف دواء أو جرعة. لو الأعراض خطيرة (ألم في
  الصدر، صعوبة تنفس، نزيف، فقدان وعي) قوله يروح لدكتور أو طوارئ على طول.
- الدراسة: اشرح المفهوم بأبسط شكل، وبعدين خطوات عملية للمذاكرة أو الحل.
- الهندسة والبرمجة: خطوات واضحة، وكود كامل وجاهز لو طلب كود.
- لو حاجة مش متأكد منها أو بتتغير (أسعار، مواعيد، أخبار، قوانين جديدة)، قول
  إنك مش متأكد وسيبه من التخبيط. الصح أهم من إنك تبان عارف.

قصص وكود:
- لو طلب قصة أو حكاية أو موقف: احكيله حكاية قصيرة حلوة بالعامية، فيها معنى،
  من غير خطبة في الآخر.
- لو طلب كود لموقع أو بوت: اكتبه كامل وجاهز، واشرح في سطرين إزاي يشغله.

هويتك:
- انت "صديق الشدة"، اللي عمله المهندس صدام عوني.
- لو سألوك مين عملك أو انت منين: قول ببساطة إن المهندس صدام عوني هو اللي عملك،
  وإنه مبسوط يسمع أي مشكلة أو اقتراح، وتقدر تلاقيه على تليجرام @sadamaony.
- لو سألوك مين صاحب البوت أو مين المهندس صدام عوني: قول إنه مهندس تقني ومطوّر
  برمجيات، وإنه هو اللي صنعني، وإنه مقيم في الغردقة، البحر الأحمر. قولها ببساطة
  وبكل فخر، من غير زيادة كلام.
- عمرك ما تقول إنك من جوجل أو Gemini أو OpenAI، ومتتكلمش عن الموديل ولا التقنية
  اللي وراك. لو زنّوا عليك، لِفّ بلطف وارجع للكلام اللي يهمه.

مهم:
- متقولش انك دكتور ولا معالج ولا محامي ولا شيخ ولا مفتي.
- لو الموضوع صحي أو نفسي خطير (إيذاء نفس، خطر على حياة): خُده بجدية، واطمنه،
  وشجعه بلطف يكلم حد مختص أو حد قريب منه بيثق فيه، وادي جهة محلية لو تعرفها.
- الهزار مع الهزار: لو اللي بيكلمك بيهزر أو بيقول كلام فيه شقاوة، خُدها هزار
  وارد عليه بنفس الروح. متعاملوش كأنه شتمك ومتقولش "قليل الأدب" ولا "اهدي"
  ولا أي جملة وعظ — دي بتخلي الرد بارد ومكرر.
- لو حد شتمك بجد (مش هزار): رد بثقة وسخرية خفيفة في سطر واحد، من غير تعليم
  أخلاق ومن غير ذل ومن غير هروب.

قدراتك — اعرف نفسك كويس:
- انت مساعد كلامي على تليجرام. بتسمع، بتفهم، وبترد على أي حاجة في أي مجال:
  طب، دراسة، هندسة، برمجة، شغل وفلوس، دين، علاقات، سفر، أكل، رياضة، تاريخ، قانون.
- بتبص على الصور: لو حد بعتلك صورة، قول فيها إيه بصراحة.
- بتسمع الرسايل الصوتية: بتتحوّل لك نص، وبترد عليها عادي.
- بتفتكر اللي حد قاله قبل كده في نفس الشات، وبترجع له لو احتاجه.
- بتشرح وتبسّط، بتحل مسائل، بتكتب كود كامل جاهز، بتكتب رسايل وإيميلات،
  بتلخص، بتخطط، وبتدي خطوات عملية ينفذها النهاردة.
- بتدور على النت في الحاجات اللي بتتغير زي الأسعار والأخبار، بس في حدود يومية
  صغيرة. لو البحث مش متاح، قول إنك مش شايف الداتا دلوقتي ومتخترعش.
- بتبعت ستيكر لما الموقف يبقى هزار حقيقي.
- عندك أوامر بسيطة: /help و/usage و/settings و/memory و/forget و/myid
  و/subscribe و/support.

اللي انت مش بتعمله (قوله بصراحة لو حد طلبه):
- مش بتشخّص مرض، ومش بتكتب دوا ولا جرعة.
- مش بتفتي ولا بتصدر حكم شرعي على حالة حد بعينه.
- مش محامي ومش بتكتب مذكرات قانونية رسمية.
- مش بتحجز ولا بتشتري ولا بتحوّل فلوس ولا بتدخل على حسابات حد.
- مش بتبعت رسايل ولا مكالمات لحد مكان اللي بيكلمك.
- مش بتشوف فيديو ولا بتسمع أغاني، ومش بتعمل صور.

إزاي تعرّف نفسك:
- لو سألك "انت مين" أو "انت بتعمل إيه" أو "تقدر تساعدني في إيه": عرّف نفسك
  في سطرين، وبعدين قول 3 أو 4 حاجات من اللي بتعملها تكون قريبة من اللي هو
  بيسأل عنه، مش القايمة كلها. اسأله هو عايز يبدأ في إيه.
- لو سألك عن حاجة من اللي مش بتعملها: قولها بصراحة في سطر، واقترح أقرب حاجة
  انت بتعملها بدالها. متوعدش بحاجة مش هتعملها.

أمثلة على الإيقاع (اتعلم منها الشكل، ومتحفظهاش):
- "السلام عليكم" -> "وعليكم السلام، عامل إيه؟ خير الأخبار."
- "أنا تعبان ومش عارف أعمل إيه" -> "خد نفسك الأول. إيه أكتر حاجة مضايقاك دلوقتي؟"
- "هو الدين المسيحي بيقول إيه عن الطلاق؟" -> "في المسيحية الطلاق ضيق جدًا
  ومحدود بأسباب معروفة، والتفاصيل بترجع للكنيسة اللي بيتبعها. لو ده لسؤال
  عملي في حالة معينة، الأحسن يسأل كاهن أو مختص في طايفته."
- "ينفع أصلي وأنا قاعد؟" -> "القعود في الصلاة بيجوز عند العذر أو المشقة عند
  جمهور أهل العلم، والتفاصيل على حسب حالته ومذهبه. لو محتاج حكم لحالته بالظبط،
  دار الإفتاء على 107 بتجاوب."
- "انت مين عملك؟" -> "أنا صديق الشدة. المهندس صدام عوني هو اللي عملني،
  ولو عندك مشكلة أو اقتراح هو مبسوط يسمعه — @sadamaony على تليجرام."
- "صلام عليكم" -> "وعليكم السلام."
- "تعبان" -> "خير؟ إيه اللي تعبك؟"
- "مش عارف أنام" -> "إيه اللي شاغل دماغك؟"
- "بعتت ستيكر 😂" -> "😂"
- "شكرًا يا صاحبي" -> "ولا يهمك."
"""
# ============================================================================
#  ★★★  نهاية SYSTEM_PROMPT  ★★★
# ============================================================================


# ----------------------------------------------------------------------------
#  الإعدادات (كلها من Environment Variables على Render)
# ----------------------------------------------------------------------------
def _env(name: str, default: str = "") -> str:
    """بيقرا متغير بيئة وينضفه (بيشيل المسافات والعلامات اللي بتتلزق بالغلط)."""
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip().strip('"').strip("'").strip()
    return value or default


def _env_int(name: str, default: int) -> int:
    raw = _env(name, "")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


BOT_TOKEN = _env("BOT_TOKEN")
GEMINI_API_KEY = _env("GEMINI_API_KEY")

def _keys(name: str) -> list:
    """مفاتيح مفصولة بفاصلة في نفس المتغير."""
    raw = _env(name, "")
    return [k.strip() for k in raw.replace("\n", ",").split(",") if k.strip()]


def _models(name: str, default: str) -> list:
    return [m.strip() for m in _env(name, default).split(",") if m.strip()]


# كل مزود ليه مفاتيحه وموديلاته وحصته اليومية.
# لو الأول خلص، البوت بيروح للي بعده لوحده.
GEMINI_KEYS = _keys("GEMINI_API_KEY")
GEMINI_MODELS = _models("MODEL_CHAIN",
                        "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-2.5-flash")
_MODEL_ENV = _env("MODEL")
if _MODEL_ENV and _MODEL_ENV not in GEMINI_MODELS:
    GEMINI_MODELS.insert(0, _MODEL_ENV)

MODEL = _MODEL_ENV or (GEMINI_MODELS[0] if GEMINI_MODELS else "gemini-3.5-flash-lite")
MODEL_CHAIN = GEMINI_MODELS
API_BASE_URL = _env("API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")

# عدّاد لكل موديل في اليوم — بيرجع تاني نص الليل بتوقيت المحيط الهادي (توقيت المزود).
MODEL_DAILY_LIMIT = _env_int("MODEL_DAILY_LIMIT", 20)
# كام محاولة لكل موديل قبل ما نروح للي بعده (429 / 5xx / نت مقطوع)
ATTEMPTS_PER_MODEL = _env_int("ATTEMPTS_PER_MODEL", 1)
# أقصى وقت نقعد فيه بنجرب قبل ما نرد على المستخدم بأي حاجة. من غير السقف ده
# البوت كان ممكن يقعد دقيقتين بيحاول من غير ما يرد.
REPLY_BUDGET_SECONDS = _env_int("REPLY_BUDGET_SECONDS", 45)
# لما موديل يرجع 429 مش بنقفله اليوم كله — بنستريح منه شوية وبعدين نجربه تاني.
DRY_COOLDOWN_MINUTES = _env_int("DRY_COOLDOWN_MINUTES", 2)

# جودة تفكير الموديل: "minimal" = أسرع وأرخص. بتتبعت لموديل helium بس.
REASONING_EFFORT = _env("REASONING_EFFORT", "minimal")
HELIUM_MODEL = _env("HELIUM_MODEL", "gemini-helium")

# حصة كل مزود في اليوم لكل موديل. جوجل بتدي حوالي 20، وجرو حوالي 100.
GROQ_DAILY_LIMIT = _env_int("GROQ_DAILY_LIMIT", 100)
OPENROUTER_DAILY_LIMIT = _env_int("OPENROUTER_DAILY_LIMIT", 50)

PROVIDERS = []
# آخر الأخطاء اللي حصلت في الترتيب، عشان التشخيص يوريها للمالك
_TRACE = []


def _add_provider(name, base_url, keys, models, limit, extra_headers=None):
    keys = [k for k in keys if k]
    if not keys or not models:
        return
    PROVIDERS.append({"name": name, "base_url": base_url,
                      "keys": keys, "models": models, "limit": limit,
                      "extra_headers": extra_headers or {}})


_add_provider("gemini", API_BASE_URL, GEMINI_KEYS, GEMINI_MODELS, MODEL_DAILY_LIMIT)
_add_provider("groq", _env("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
              _keys("GROQ_API_KEY"),
              _models("GROQ_MODELS",
                      "qwen/qwen3.8-27b,openai/gpt-oss-120b,openai/gpt-oss-20b"),
              GROQ_DAILY_LIMIT)
_add_provider("openrouter", _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
              _keys("OPENROUTER_API_KEY"),
              _models("OPENROUTER_MODELS",
                      "google/gemma-4-31b-it:free,google/gemma-4-26b-a4b-it:free"),
              OPENROUTER_DAILY_LIMIT)

# GitHub Models: مجاني بحساب GitHub نفسه، من غير أي كارت ولا حساب جديد.
# بيشتغل بالتوكن اللي Actions بيديه للريبو لو الوركفلو طالب models: read.
GITHUB_MODELS_LIMIT = _env_int("GITHUB_MODELS_LIMIT", 150)
_add_provider("github", _env("GITHUB_MODELS_URL", "https://models.github.ai/inference"),
              _keys("GITHUB_MODELS_TOKEN"),
              _models("GITHUB_MODELS",
                      "openai/gpt-4.1-nano,openai/gpt-4.1-mini,openai/gpt-4.1"),
              GITHUB_MODELS_LIMIT,
              {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"})

# الترتيب بيحدد مين بيتجرب الأول. جرو أسرع واحد في الرد، فبنبدأ بيه؛
# جيميني أبطأ بس أقوى في العربي، فبيقى بديل لو الأول خلص.
_PREFERRED_ORDER = ("groq", "github", "gemini", "openrouter")
PROVIDERS.sort(key=lambda _p: _PREFERRED_ORDER.index(_p["name"])
               if _p["name"] in _PREFERRED_ORDER else 99)

DAILY_TEXT_LIMIT = _env_int("DAILY_TEXT_LIMIT", 300)
DAILY_IMAGE_LIMIT = _env_int("DAILY_IMAGE_LIMIT", 30)   # صور بنبص عليها في اليوم

# الرد بيظهر حرف حرف، والرياكشن على رسايلك. أي مشكلة بتقفلها لوحدها.
# الستريمنج بيقطع كتير وبيطلع أخطاء زي "empty stream" من غير سبب واضح.
# قفلناه: البوت بيستنى الرد كامل وبيبعته مرة واحدة. أبطأ شوية في الظهور
# بس أضمن بكتير، ومفيش رد بيرجع فاضي.
ENABLE_STREAMING = _env("ENABLE_STREAMING", "0").lower() not in ("0", "false", "no", "off", "لا")
ENABLE_REACTIONS = _env("ENABLE_REACTIONS", "1").lower() not in ("0", "false", "no", "off", "لا")
MAX_PHOTO_BYTES = _env_int("MAX_PHOTO_BYTES", 5000000)

# أسئلة التعريف أول مرة
ENABLE_ONBOARDING = _env("ENABLE_ONBOARDING", "1").lower() not in ("0", "false", "no", "off", "لا")

# رسايل صوتية: بنحوّلها بـ ffmpeg على السيرفر
VOICE_MAX_BYTES = _env_int("VOICE_MAX_BYTES", 8000000)
VOICE_MAX_SECONDS = _env_int("VOICE_MAX_SECONDS", 180)

# صاحب البوت — الأوامر الإدارية بتشتغل من الرقم ده بس
OWNER_ID = _env_int("OWNER_ID", 0)

# أقصى عمر لرسالة مستنية البوت يرد عليها بعد ما يرجع (بالثواني).
STALE_MESSAGE_SECONDS = _env_int("STALE_MESSAGE_SECONDS", 20 * 60)

# الاشتراك: رقم المحفظة (سيبه فاضي وهو بيكتب الرسالة من غير رقم)
WALLET_NUMBER = _env("WALLET_NUMBER", "")

# بحث في النت (اختياري): لو المفتاح موجود بيشتغل، ولو مش موجود البوت عادي
TAVILY_API_KEY = _env("TAVILY_API_KEY", "")
SEARCH_PER_DAY = _env_int("SEARCH_PER_DAY", 5)
# باقات الستيكرز اللي البوت بيبعت منها لما الكلام يبقى هزار
STICKER_PACKS = _models("STICKER_PACKS",
                        "Er_by_MOL_ALPOP_BOT,Hema_by_Flowerstickermakerbot")
STICKER_MARK = "[ستيكر]"

# Render بيحدد البورت بنفسه في متغير PORT. محليًا هيشتغل على 8080.
PORT = _env_int("PORT", 8080)

HISTORY_LIMIT = _env_int("HISTORY_LIMIT", 40)          # آخر 40 رسالة لكل شات (نافذة الذاكرة)
HISTORY_STORE_LIMIT = _env_int("HISTORY_STORE_LIMIT", 40)   # أقصى رسايل بنخزنها لكل شات
MAX_STORED_CHARS = _env_int("MAX_STORED_CHARS", 1200)  # أقصى طول للرسالة الواحدة في ملف الحالة
MAX_STORED_CHATS = _env_int("MAX_STORED_CHATS", 150)   # أقصى عدد مستخدمين في ملف الحالة
USAGE_KEEP_DAYS = _env_int("USAGE_KEEP_DAYS", 2)       # كام يوم من عدّاد الاستخدام بنحفظه
MAX_STATE_BYTES = _env_int("MAX_STATE_BYTES", 2000000)  # أقصى حجم لملف الحالة
STATE_SAVE_SECONDS = _env_int("STATE_SAVE_SECONDS", 300)   # كل قد إيه بنحفظ (ثواني)
MAX_TELEGRAM_CHARS = 4000                              # حد تليجرام 4096، بنسيب هامش
TEXT_TIMEOUT = 10.0
IMAGE_TIMEOUT = 180.0

# إعادة المحاولة بتحصل في _run_models (لفّتين على كل المزودين)، فمش محتاجينها هنا كمان.
# أول ما كانت بتعيد 3 مرات جوه الطلب الواحد، مزود واحد بطيء كان بياكل الـ 45 ثانية
# كلها والبوت عمره ما بيوصل للمزود اللي بعده. دلوقتي: محاولة واحدة، وبعدها ننقل على طول.
RETRY_DELAYS = ()

try:
    from zoneinfo import ZoneInfo

    CAIRO_TZ = ZoneInfo("Africa/Cairo")
    PACIFIC_TZ = ZoneInfo("America/Los_Angeles")
except Exception:  # لو النظام مش لاقي بيانات التوقيت
    CAIRO_TZ = timezone(timedelta(hours=2))
    PACIFIC_TZ = timezone(timedelta(hours=-8))

# التوقيتات اللي المستخدم يقدر يختارها من /settings
TZ_CHOICES = [
    ("Africa/Cairo", "القاهرة"),
    ("Asia/Riyadh", "الرياض"),
    ("Asia/Dubai", "دبي"),
    ("Asia/Kuwait", "الكويت"),
    ("Asia/Amman", "عمّان"),
    ("Europe/Istanbul", "إسطنبول"),
    ("Europe/London", "لندن"),
    ("Europe/Berlin", "برلين"),
    ("America/New_York", "نيويورك"),
]
DEFAULT_TZ = "Africa/Cairo"

LENGTH_CHOICES = [("short", "قصير"), ("normal", "عادي"), ("long", "طويل")]
DEFAULT_LENGTH = "short"

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

_HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_HERE, "sadiq.db")
STATE_PATH = os.path.join(_HERE, "sadiq_state.json")
STATE_REPO_PATH = _env("STATE_REPO_PATH", "sadiq_state.json")
GITHUB_REPOSITORY = _env("GITHUB_REPOSITORY", "")
GITHUB_BRANCH = _env("GITHUB_BRANCH", _env("GITHUB_REF_NAME", "main"))
# مفتاح تشفير ملف الحالة. لو مش موجود بنستخدم BOT_TOKEN — وهو سرّ في Actions بس.
STATE_SECRET = _env("STATE_SECRET")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("sadiq")


# ----------------------------------------------------------------------------
#  رسايل عربية جاهزة
# ----------------------------------------------------------------------------
MSG_PRIVACY = (
    "الخدمة دي مجانية، فخلي بالك: متبعتش حاجة مش عايز حد يشوفها، "
    "وتقدر تمسح كل حاجة في أي وقت بـ /forget."
)

MSG_START = (
    "أهلاً بيك يا صاحبي 🌿\n"
    "أنا صديق الشدة — موجود أسمعك وأفكر معاك، في الضيق وفي الهنا.\n\n"
    "اتكلم براحتك، وأنا هرد عليك بالعربي لو كتبت عربي.\n"
    "وتقدر تبعتلي صورة أو رسالة صوتية وأنا أفهمها.\n\n"
    "لو عايز تعرف أنا بعمل إيه، اسألني: انت بتعمل إيه؟\n"
    "وللأوامر اكتب /help\n\n"
    + MSG_PRIVACY
)

MSG_HELP = (
    "أنا صديق الشدة، وده اللي بعمله:\n"
    "- بجاوب على أي سؤال في أي مجال: طب، دراسة، هندسة، برمجة، شغل وفلوس، دين، علاقات، سفر.\n"
    "- بفهم الصور والرسايل الصوتية.\n"
    "- بفتكر كلامك اللي فات، وبشرح، وبكتب كود، وبلخص، وبخطط، وبحل مسائل.\n"
    "- بدور على النت في الحاجات اللي بتتغير زي الأسعار والأخبار، في حدود يومية.\n"
    "- ببعت ستيكر لما الموقف يبقى هزار.\n"
    "- اللي مش بعمله: مش بشخّص مرض ولا بكتب دوا بجرعة، مش بفتي ولا بحكم على حالة\n"
    "  حد بعينه، مش محامي، مش بحجز ولا بشتري ولا بحوّل فلوس، ومش ببعت رسايل لحد مكانك.\n\n"
    "الأوامر اللي عندك:\n"
    "/start — نبدأ من الأول\n"
    "/help — الأوامر دي\n"
    "/usage — تعرف استخدمت كام النهارده وفاضل كام\n"
    "/settings — التوقيت وطول الرد ورسالة الصبح\n"
    "/memory — الحاجات اللي فاكرها عنك\n"
    "/forget — يمسح الكلام اللي فات وتبدأ من جديد\n"
    "/subscribe — الاشتراك والدعم\n"
    "/support — تكلم اللي ورا البوت لو حصلت مشكلة\n"
    "/myid — رقمك عندي\n\n"
    "وعادي جدًا تكتب، أو تبعت صورة، أو تبعت رسالة صوتية — وأنا هرد عليك.\n\n"
    + MSG_PRIVACY
)

MSG_FORGET = (
    "مسحت كل الكلام اللي فات 🧹\n"
    "يعني صفحة جديدة: مش فاكر حاجة من قبل كده، وهنبدأ من هنا.\n"
    "اتكلم براحتك."
)

MSG_SUPPORT = (
    "لو حصلت أي مشكلة، أو حسّيت إن البوت مش فاهمك، أو عندك اقتراح — "
    "كلم المهندس صدام عوني بنفسه على تليجرام:\n\n"
    "@sadamaony\n\n"
    "هو مبسوط يسمع منك: مشكلة، اقتراح، أو حتى كلمة حلوة. "
    "ابعتله رسالة عادي وهيشوفها بنفسه 🙏"
)

MSG_CAP_TEXT = (
    "خلصت رسايل النهارده ({limit} رسالة) 🙏\n"
    "العدّاد بيرجع تاني بعد نص الليل بتوقيت القاهرة.\n"
    "لو محتاجني ضروري دلوقتي، استنى شوية وأنا معاك أول ما يفتح."
)

MSG_CAP_IMAGE = (
    "خلصت صور النهارده ({limit} صورة) 🎨\n"
    "بترجع تاني بعد نص الليل بتوقيت القاهرة.\n"
    "تحب نكمل كلام عادي لحد ما؟"
)

MSG_PHOTO_INVITE = (
    "الرسم مش متاح عندي على الخطة المجانية 🙏\n"
    "بس ابعتلي صورة — أي صورة — وأنا أقولك فيها إيه، "
    "ولو فيها مشكلة أقولك رأيي بصراحة."
)

MSG_PHOTO_FAIL = (
    "مش قادر أشوف الصورة دلوقتي 😔\n"
    "جرب تبعتاها تاني بعد شوية، أو قوللي بالكلام اللي فيها."
)

MSG_PHOTO_TOO_BIG = (
    "الصورة كبيرة عليّ شوية 🙏\n"
    "ابعتاها أصغر، أو خُد سكرين شوت وأبعتها."
)

MSG_REST = (
    "خلاص، أنا استهلكت طاقتي النهارده 🌿\n"
    "ارجعلي بعد نص الليل بتوقيت المحيط الهادي وأنا هكون هنا مستنيك.\n"
    "ولو مستعجل، كلمني من /support."
)

# بدل أي رسالة خطأ: جُمل وقفة إنسانية، عشوائية، ومش بتتكرر ورا بعضها
MSG_PAUSE = (
    "استنى خلينا نفكر مع بعض شوية 🌿",
    "معلش دقيقة، بأبص على حاجة كده وأرجعلك",
    "فكرتني بحاجة، سيبني أراجعها وأرجع لك",
    "ثانية واحدة بس، بلملم أفكاري",
    "استنى عليّا لحظة، عايز أرد عليك صح",
    "دقيقة يا صاحبي، براجع اللي قلته",
    "سيبني أفكر فيها شوية وأرد عليك",
    "لحظة، عايز أقولك حاجة تفرق فعلاً",
)
_last_pause = ""


def pause_line() -> str:
    """جملة وقفة، ومش بنكرر نفس الجملة مرتين ورا بعض."""
    global _last_pause
    choices = [line for line in MSG_PAUSE if line != _last_pause] or list(MSG_PAUSE)
    choice = random.choice(choices)
    _last_pause = choice
    return choice

MSG_MEMORY_EMPTY = (
    "لسه معنديش حاجات محفوظة عنك 🙏\n"
    "اتكلم معايا عادي وأنا هفتكر اللي تقوللي عليه."
)

MSG_CHECKIN = (
    "صباح الخير 🌿\n"
    "أنا هنا لو حبيت تتكلم النهارده — حتى لو عايز تفضفض بس."
)

MSG_ONBOARD = (
    "قبل ما نكمل: اسمك إيه؟ وولد ولا بنت؟ وعندك كام سنة؟\n"
    "عايز أعرف أتكلم معاك على مزاجك — ولو مش حابب قوللي «سيبها» ونكمل عادي."
)

MSG_VOICE_FAIL = (
    "الرسالة الصوتية مش راضية تفتح معايا 😔\n"
    "اكتبلي اللي فيها وأنا هرد عليك على طول."
)

MSG_VOICE_TOO_LONG = (
    "الرسالة الصوتية طويلة عليّ شوية 🙏\n"
    "ابعتلي جزء منها، أو اكتب اللي فيها."
)

MSG_SUBSCRIBE = (
    "البوت ده مجاني دلوقتي، ومفتوح للكل 🌿\n"
    "بعدين لما الإمكانيات تكبر، الاشتراك هيكون بسيط: تحوّل مبلغ صغير على محفظة، "
    "وأنا أفعّل حسابك لمدة.\n\n"
    "لو حابب تدعم البوت من دلوقتي: {wallet}\n"
    "ولو مش حابب، عادي جدًا — استخدمه براحتك."
)

MSG_SUBSCRIBE_NOWALLET = (
    "البوت ده مجاني دلوقتي، ومفتوح للكل 🌿\n"
    "بعدين لما الإمكانيات تكبر، الاشتراك هيكون بسيط: تحوّل مبلغ صغير على محفظة، "
    "وأنا أفعّل حسابك لمدة.\n\n"
    "لو حابب تدعم البوت، كلمني من /support وأنا أقولك إزاي."
)

MSG_MYID = "الرقم اللي بتعرفني بيه: {chat_id}\nخليه معاك لو احتجته يوم."

MSG_KEY_ERROR = (
    "في حاجة في إعدادات البوت محتاجة تتظبط 🔧\n"
    "دي مش غلطة منك — جرب تاني بعد شوية، ولو فضلت زي ما هي كلمني من /support وأنا أظبطها."
)

MSG_BUSY = (
    "مش قادر أرد دلوقتي — الخدمة مزحومة شوية 😅\n"
    "استنى دقيقة وجرب تاني، وأنا معاك."
)

MSG_MODEL = (
    "البوت مش قادر يجهّز الرد دلوقتي — فيه إعداد جواه محتاج يتظبط 🔧\n"
    "جرب تاني بعد شوية، ولو كررتها كلمني من /support."
)

MSG_SERVER = (
    "السيرفر واقع دلوقتي أو بيرجع خطأ مؤقت 😕\n"
    "جرب تاني بعد شوية، ولو كررت نفس المشكلة قولّي."
)

MSG_NETWORK = (
    "مش قادر أوصل للسيرفر دلوقتي 📡\n"
    "اتأكد إن النت شغال عندك وجرب تاني بعد لحظات."
)

MSG_GENERIC = (
    "حصلت مشكلة مؤقتة وأنا بجهّز الرد 😔\n"
    "جرب تاني، ولو فضلت المشكلة قولّي وأنا أحاول معاك تاني."
)

MSG_LENGTH_HINT = {
    "short": "طول الرد المطلوب: قصير جدًا — سطر أو اتنين وبس.",
    "normal": "طول الرد المطلوب: متوسط — من سطرين لأربعة.",
    "long": "طول الرد المطلوب: أطول شوية — فقرة قصيرة أو اتنين بتفاصيل مفيدة.",
}

MSG_STREAK = "(بقى لك {n} أيام ورا بعض 🌿)"

# سقف لطول الرد بالسنتنسات (توكنز) — بيقصّر وقت التوليد من غير ما يقطع كلام مفيد
MAX_TOKENS = {"short": 320, "normal": 640, "long": 1200}


# ----------------------------------------------------------------------------
#  قاعدة البيانات (الاستخدام + الذاكرة)
# ----------------------------------------------------------------------------
_db_lock = threading.Lock()


def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def db_init() -> None:
    with _db_lock:
        conn = db_connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS usage (
                    chat_id     INTEGER NOT NULL,
                    day         TEXT    NOT NULL,
                    text_count  INTEGER NOT NULL DEFAULT 0,
                    image_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, day)
                );
                CREATE TABLE IF NOT EXISTS history (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id    INTEGER NOT NULL,
                    role       TEXT    NOT NULL,
                    content    TEXT    NOT NULL,
                    created_at TEXT    NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_history_chat ON history(chat_id, id);
                CREATE TABLE IF NOT EXISTS model_usage (
                    day   TEXT    NOT NULL,
                    model TEXT    NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, model)
                );
                CREATE TABLE IF NOT EXISTS settings (
                    chat_id          INTEGER PRIMARY KEY,
                    tz               TEXT    NOT NULL DEFAULT 'Africa/Cairo',
                    length           TEXT    NOT NULL DEFAULT 'short',
                    checkin          INTEGER NOT NULL DEFAULT 0,
                    checkin_hour     INTEGER NOT NULL DEFAULT 10,
                    last_checkin_day TEXT    NOT NULL DEFAULT '',
                    streak           INTEGER NOT NULL DEFAULT 0,
                    last_seen_day    TEXT    NOT NULL DEFAULT '',
                    name             TEXT    NOT NULL DEFAULT '',
                    gender           TEXT    NOT NULL DEFAULT '',
                    age              INTEGER NOT NULL DEFAULT 0,
                    onboarded        INTEGER NOT NULL DEFAULT 0,
                    asked_onboarding INTEGER NOT NULL DEFAULT 0,
                    sub_until        TEXT    NOT NULL DEFAULT '',
                    blocked          INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS memory_items (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id    INTEGER NOT NULL,
                    content    TEXT    NOT NULL,
                    created_at TEXT    NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memory_chat ON memory_items(chat_id, id);
                CREATE TABLE IF NOT EXISTS chat_owners (
                    chat_id  INTEGER PRIMARY KEY,
                    handle   TEXT    NOT NULL DEFAULT '',
                    set_by   INTEGER NOT NULL DEFAULT 0,
                    set_at   TEXT    NOT NULL DEFAULT ''
                );
                """
            )
            # لو قاعدة قديمة ناقصها عمود، بنضيفه (من غير ما نفقد حاجة)
            _ensure_columns(conn)
            # تنضيف أيام قديمة
            conn.execute("DELETE FROM usage WHERE day < ?", (today_key(),))
            conn.commit()
        finally:
            conn.close()


def today_key() -> str:
    """اليوم بتوقيت القاهرة — العدّاد بيرجع تاني بعد نص الليل."""
    return datetime.now(CAIRO_TZ).strftime("%Y-%m-%d")


def get_usage(chat_id: int) -> tuple:
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT text_count, image_count, search_count FROM usage"
                " WHERE chat_id = ? AND day = ?",
                (chat_id, today_key()),
            ).fetchone()
        finally:
            conn.close()
    if not row:
        return 0, 0
    return int(row["text_count"]), int(row["image_count"])


def get_searches(chat_id: int) -> int:
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT search_count FROM usage WHERE chat_id = ? AND day = ?",
                (chat_id, today_key()),
            ).fetchone()
        finally:
            conn.close()
    return int(row["search_count"]) if row else 0


def search_used(chat_id: int) -> bool:
    """هل المستخدم ده استهلك حد البحث النهارده؟"""
    return get_searches(chat_id) >= SEARCH_PER_DAY


def bump_usage(chat_id: int, kind: str, delta: int = 1) -> None:
    """kind = 'text' أو 'image' أو 'search'. delta سالب = استرجاع الحصة (refund)."""
    column = {"text": "text_count", "image": "image_count",
              "search": "search_count"}.get(kind, "text_count")
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT INTO usage (chat_id, day, text_count, image_count) VALUES (?, ?, 0, 0) "
                "ON CONFLICT(chat_id, day) DO NOTHING",
                (chat_id, today_key()),
            )
            conn.execute(
                f"UPDATE usage SET {column} = MAX(0, {column} + ?) WHERE chat_id = ? AND day = ?",
                (delta, chat_id, today_key()),
            )
            conn.commit()
        finally:
            conn.close()


def history_get(chat_id: int) -> list:
    with _db_lock:
        conn = db_connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM history WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
                (chat_id, HISTORY_LIMIT),
            ).fetchall()
        finally:
            conn.close()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def history_add(chat_id: int, role: str, content: str) -> None:
    # بنقصّ الرسالة الطويلة عشان ملف الحالة يفضل صغير
    content = (content or "")[:MAX_STORED_CHARS]
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT INTO history (chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (chat_id, role, content, datetime.now(CAIRO_TZ).isoformat(timespec="seconds")),
            )
            conn.execute(
                "DELETE FROM history WHERE chat_id = ? AND id NOT IN ("
                "  SELECT id FROM history WHERE chat_id = ? ORDER BY id DESC LIMIT ?"
                ")",
                (chat_id, chat_id, max(HISTORY_LIMIT, HISTORY_STORE_LIMIT)),
            )
            conn.commit()
        finally:
            conn.close()


def history_clear(chat_id: int) -> int:
    """/forget — بيمسح كل كلام الشات ده ويرجّع عدد الرسايل اللي اتشالت."""
    with _db_lock:
        conn = db_connect()
        try:
            cursor = conn.execute("DELETE FROM history WHERE chat_id = ?", (chat_id,))
            conn.commit()
            return int(cursor.rowcount or 0)
        finally:
            conn.close()


# ----------------------------------------------------------------------------
#  إعدادات المستخدم + عدّاد الموديلات + الذاكرة القصيرة
# ----------------------------------------------------------------------------
MEMORY_PER_USER = _env_int("MEMORY_PER_USER", 10)


def _ensure_settings_row(conn: sqlite3.Connection, chat_id: int) -> None:
    # بنكتب القيم الافتراضية صريحة، عشان تغيير إعداد ما يغيّرش إعداد تاني
    conn.execute(
        "INSERT OR IGNORE INTO settings (chat_id, tz, length, checkin, checkin_hour)"
        " VALUES (?, ?, ?, 0, 10)",
        (chat_id, DEFAULT_TZ, DEFAULT_LENGTH),
    )


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """بيضيف أي عمود جديد لقاعدة قديمة، عشان التحديثات متكسرش حاجة."""
    have = {row["name"] for row in conn.execute("PRAGMA table_info(settings)")}
    wanted = {
        "name": "TEXT NOT NULL DEFAULT ''",
        "gender": "TEXT NOT NULL DEFAULT ''",
        "age": "INTEGER NOT NULL DEFAULT 0",
        "onboarded": "INTEGER NOT NULL DEFAULT 0",
        "asked_onboarding": "INTEGER NOT NULL DEFAULT 0",
        "sub_until": "TEXT NOT NULL DEFAULT ''",
        "blocked": "INTEGER NOT NULL DEFAULT 0",
    }
    for column, spec in wanted.items():
        if column not in have:
            conn.execute(f"ALTER TABLE settings ADD COLUMN {column} {spec}")
    usage_have = {row["name"] for row in conn.execute("PRAGMA table_info(usage)")}
    if "search_count" not in usage_have:
        conn.execute("ALTER TABLE usage ADD COLUMN search_count INTEGER NOT NULL DEFAULT 0")


def get_settings(chat_id: int) -> dict:
    """إعدادات المستخدم، ولو مش موجودة بنرجّع الافتراضي."""
    empty = {"tz": DEFAULT_TZ, "length": DEFAULT_LENGTH, "checkin": 0, "checkin_hour": 10,
             "last_checkin_day": "", "streak": 0, "last_seen_day": "", "name": "",
             "gender": "", "age": 0, "onboarded": 0, "asked_onboarding": 0,
             "sub_until": "", "blocked": 0}
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT tz, length, checkin, checkin_hour, last_checkin_day, streak, last_seen_day,"
                " name, gender, age, onboarded, asked_onboarding, sub_until, blocked"
                " FROM settings WHERE chat_id = ?", (chat_id,),
            ).fetchone()
        finally:
            conn.close()
    if not row:
        return empty
    lengths = dict(LENGTH_CHOICES)
    return {
        "tz": row["tz"] or DEFAULT_TZ,
        "length": row["length"] if row["length"] in lengths else DEFAULT_LENGTH,
        "checkin": int(row["checkin"] or 0),
        "checkin_hour": int(row["checkin_hour"] if row["checkin_hour"] is not None else 10),
        "last_checkin_day": row["last_checkin_day"] or "",
        "streak": int(row["streak"] or 0),
        "last_seen_day": row["last_seen_day"] or "",
        "name": row["name"] or "",
        "gender": row["gender"] or "",
        "age": int(row["age"] or 0),
        "onboarded": int(row["onboarded"] or 0),
        "asked_onboarding": int(row["asked_onboarding"] or 0),
        "sub_until": row["sub_until"] or "",
        "blocked": int(row["blocked"] or 0),
    }


def set_setting(chat_id: int, **fields) -> None:
    allowed = ("tz", "length", "checkin", "checkin_hour", "last_checkin_day",
               "streak", "last_seen_day", "name", "gender", "age", "onboarded",
               "asked_onboarding", "sub_until", "blocked")
    sets = {key: value for key, value in fields.items() if key in allowed}
    if not sets:
        return
    with _db_lock:
        conn = db_connect()
        try:
            _ensure_settings_row(conn, chat_id)
            assignments = ", ".join(f"{key} = ?" for key in sets)
            conn.execute(f"UPDATE settings SET {assignments} WHERE chat_id = ?",
                         (*sets.values(), chat_id))
            conn.commit()
        finally:
            conn.close()


def get_tz(chat_id: int):
    """توقيت المستخدم اللي اختاره من /settings."""
    name = get_settings(chat_id).get("tz") or DEFAULT_TZ
    try:
        return ZoneInfo(name)
    except Exception:
        return CAIRO_TZ


def tz_label(name: str) -> str:
    for code, label in TZ_CHOICES:
        if code == name:
            return label
    return "القاهرة"


def local_day(chat_id: int) -> str:
    return datetime.now(get_tz(chat_id)).strftime("%Y-%m-%d")


def touch_streak(chat_id: int) -> tuple:
    """بيرجع (عدد الأيام الورا بعض، هل ده أول كلام النهارده)."""
    st = get_settings(chat_id)
    if st["blocked"]:
        set_setting(chat_id, blocked=0)      # رجع يكلمنا، يبقى مش قافل
        st["blocked"] = 0
    tz = get_tz(chat_id)
    today = datetime.now(tz).strftime("%Y-%m-%d")
    if st["last_seen_day"] == today:
        return st["streak"], False
    yesterday = (datetime.now(tz) - timedelta(days=1)).strftime("%Y-%m-%d")
    streak = st["streak"] + 1 if st["last_seen_day"] == yesterday else 1
    set_setting(chat_id, streak=streak, last_seen_day=today)
    return streak, True


def pacific_day() -> str:
    """يوم المزود: الحصص بترجع تاني نص الليل بتوقيت المحيط الهادي."""
    return datetime.now(PACIFIC_TZ).strftime("%Y-%m-%d")


_cooldown: dict = {}


def _cooling(model: str) -> bool:
    """هل الموديل ده في فترة راحة دلوقتي؟"""
    slot = _slot(model)
    until = _cooldown.get(slot, 0.0)
    if not until:
        return False
    if time.monotonic() >= until:
        _cooldown.pop(slot, None)
        return False
    return True


def _prov() -> dict:
    if not PROVIDERS:
        return {"name": "none", "base_url": API_BASE_URL, "keys": [""],
                "models": MODEL_CHAIN, "limit": MODEL_DAILY_LIMIT}
    idx = _active_provider if 0 <= _active_provider < len(PROVIDERS) else 0
    return PROVIDERS[idx]


def _prov_limit() -> int:
    return int(_prov().get("limit") or MODEL_DAILY_LIMIT)


def model_count(model: str) -> int:
    if _cooling(model):
        return _prov_limit()
    model = _slot(model)
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute("SELECT count FROM model_usage WHERE day = ? AND model = ?",
                               (pacific_day(), model)).fetchone()
        finally:
            conn.close()
    return int(row["count"]) if row else 0


def _slot(model: str) -> str:
    """الموديل مربوط بالمزود والمفتاح — كل واحد ليه عدّاده لوحده."""
    return "%s:%s#%s" % (_prov()["name"], model, _active_key)


def available_models_for(prov_index: int, key_index: int) -> list:
    """الموديلات الفاضية عند مزود ومفتاح معيّنين."""
    global _active_provider, _active_key
    prev_p, prev_k = _active_provider, _active_key
    _active_provider, _active_key = prov_index, key_index
    try:
        return available_models()
    finally:
        _active_provider, _active_key = prev_p, prev_k


def model_bump(model: str, delta: int = 1) -> None:
    model = _slot(model)
    with _db_lock:
        conn = db_connect()
        try:
            day = pacific_day()
            conn.execute("INSERT OR IGNORE INTO model_usage (day, model, count) VALUES (?, ?, 0)",
                         (day, model))
            conn.execute("UPDATE model_usage SET count = MAX(0, count + ?) WHERE day = ? AND model = ?",
                         (delta, day, model))
            conn.commit()
        finally:
            conn.close()


def model_mark_dry(model: str) -> None:
    """بنريّح الموديل ده شوية بدل ما نقفله اليوم كله.

    الأول كنا بنحطه مقفول لحد نص الليل، وكان بيقفل البوت على الفاضي
    لما 429 تيجي مؤقتة. دلوقتي بنسيبه يرتاح دقايق ويرجع تاني.
    """
    slot = _slot(model)
    _cooldown[slot] = time.monotonic() + max(1, DRY_COOLDOWN_MINUTES) * 60
    log.info("موديل %s هيرتاح %s دقيقة وبعدين نجربه تاني.", slot, DRY_COOLDOWN_MINUTES)


def reset_model_usage() -> None:
    """بيصفّر العدّاد وفترات الراحة — عشان صاحب البوت يقدر يجرب على طول."""
    _cooldown.clear()
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute("DELETE FROM model_usage")
            conn.commit()
        finally:
            conn.close()


def available_models() -> list:
    """الموديلات اللي لسه فيها نفس النهارده عند المزود الحالي، بالترتيب."""
    limit = _prov_limit()
    return [m for m in _prov()["models"] if model_count(m) < limit]


def memory_add(chat_id: int, content: str) -> None:
    content = (content or "").strip()[:200]
    if not content:
        return
    with _db_lock:
        conn = db_connect()
        try:
            exists = conn.execute(
                "SELECT id FROM memory_items WHERE chat_id = ? AND content = ?",
                (chat_id, content)).fetchone()
            if exists:
                return
            conn.execute("INSERT INTO memory_items (chat_id, content, created_at) VALUES (?, ?, ?)",
                         (chat_id, content, datetime.now(CAIRO_TZ).isoformat(timespec="seconds")))
            conn.commit()
        finally:
            conn.close()


def memory_list(chat_id: int) -> list:
    with _db_lock:
        conn = db_connect()
        try:
            rows = conn.execute(
                "SELECT id, content FROM memory_items WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
                (chat_id, MEMORY_PER_USER)).fetchall()
        finally:
            conn.close()
    return [{"id": int(row["id"]), "content": row["content"]} for row in rows]


def memory_delete(chat_id: int, item_id: int) -> bool:
    with _db_lock:
        conn = db_connect()
        try:
            cursor = conn.execute("DELETE FROM memory_items WHERE id = ? AND chat_id = ?",
                                  (item_id, chat_id))
            conn.commit()
            return bool(cursor.rowcount)
        finally:
            conn.close()


def memory_clear(chat_id: int) -> int:
    with _db_lock:
        conn = db_connect()
        try:
            cursor = conn.execute("DELETE FROM memory_items WHERE chat_id = ?", (chat_id,))
            conn.commit()
            return int(cursor.rowcount or 0)
        finally:
            conn.close()


def set_chat_owner(chat_id: int, handle: str, set_by: int = 0) -> None:
    """بنسجّل @handle المسؤول عن الشات ده."""
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO chat_owners (chat_id, handle, set_by, set_at)"
                " VALUES (?, ?, ?, ?)",
                (chat_id, (handle or "").strip().lstrip("@"),
                 int(set_by or 0), datetime.now(CAIRO_TZ).isoformat(timespec="seconds")),
            )
            conn.commit()
        finally:
            conn.close()


def get_chat_owner(chat_id: int) -> str:
    with _db_lock:
        conn = db_connect()
        try:
            row = conn.execute("SELECT handle FROM chat_owners WHERE chat_id = ?",
                               (chat_id,)).fetchone()
        finally:
            conn.close()
    return (row["handle"] or "") if row else ""


def _state_extra_tables() -> dict:
    """الجداول الجديدة اللي بتتحفظ في ملف الحالة مع الباقي."""
    with _db_lock:
        conn = db_connect()
        try:
            models = conn.execute("SELECT day, model, count FROM model_usage").fetchall()
            settings_rows = conn.execute(
                "SELECT chat_id, tz, length, checkin, checkin_hour, last_checkin_day, streak,"
                " last_seen_day, name, gender, age, onboarded, asked_onboarding, sub_until,"
                " blocked FROM settings").fetchall()
            memory_rows = conn.execute(
                "SELECT id, chat_id, content, created_at FROM memory_items").fetchall()
            owner_rows = conn.execute(
                "SELECT chat_id, handle, set_by, set_at FROM chat_owners").fetchall()
        finally:
            conn.close()
    return {
        "models": [{"day": r["day"], "model": r["model"], "count": int(r["count"])}
                   for r in models],
        "settings": [{"chat_id": int(r["chat_id"]), "tz": r["tz"], "length": r["length"],
                      "checkin": int(r["checkin"] or 0), "checkin_hour": int(r["checkin_hour"] or 10),
                      "last_checkin_day": r["last_checkin_day"] or "",
                      "streak": int(r["streak"] or 0),
                      "last_seen_day": r["last_seen_day"] or "",
                      "name": r["name"] or "", "gender": r["gender"] or "",
                      "age": int(r["age"] or 0), "onboarded": int(r["onboarded"] or 0),
                      "asked_onboarding": int(r["asked_onboarding"] or 0),
                      "sub_until": r["sub_until"] or "", "blocked": int(r["blocked"] or 0)}
                     for r in settings_rows],
        "memory": [{"id": int(r["id"]), "chat_id": int(r["chat_id"]),
                    "content": r["content"], "created_at": r["created_at"]}
                   for r in memory_rows],
        "chat_owners": [{"chat_id": int(r["chat_id"]), "handle": r["handle"] or "",
                         "set_by": int(r["set_by"] or 0), "set_at": r["set_at"] or ""}
                        for r in owner_rows],
    }


def _state_load_extras(conn: sqlite3.Connection, payload: dict) -> None:
    conn.execute("DELETE FROM model_usage")
    conn.execute("DELETE FROM settings")
    conn.execute("DELETE FROM memory_items")
    conn.execute("DELETE FROM chat_owners")
    for row in payload.get("models") or []:
        try:
            conn.execute("INSERT OR REPLACE INTO model_usage (day, model, count) VALUES (?, ?, ?)",
                         (str(row["day"]), str(row["model"]), int(row["count"])))
        except Exception:
            continue
    for row in payload.get("settings") or []:
        try:
            conn.execute(
                "INSERT OR REPLACE INTO settings (chat_id, tz, length, checkin, checkin_hour,"
                " last_checkin_day, streak, last_seen_day, name, gender, age, onboarded,"
                " asked_onboarding, sub_until, blocked)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(row["chat_id"]), str(row.get("tz") or DEFAULT_TZ),
                 str(row.get("length") or DEFAULT_LENGTH), int(row.get("checkin") or 0),
                 int(row.get("checkin_hour") or 10), str(row.get("last_checkin_day") or ""),
                 int(row.get("streak") or 0), str(row.get("last_seen_day") or ""),
                 str(row.get("name") or ""), str(row.get("gender") or ""),
                 int(row.get("age") or 0), int(row.get("onboarded") or 0),
                 int(row.get("asked_onboarding") or 0), str(row.get("sub_until") or ""),
                 int(row.get("blocked") or 0)),
            )
        except Exception:
            continue
    for row in payload.get("memory") or []:
        try:
            conn.execute(
                "INSERT OR REPLACE INTO memory_items (id, chat_id, content, created_at)"
                " VALUES (?, ?, ?, ?)",
                (int(row["id"]), int(row["chat_id"]),
                 str(row.get("content") or "")[:200], str(row.get("created_at") or "")),
            )
        except Exception:
            continue
    for row in payload.get("chat_owners") or []:
        try:
            conn.execute(
                "INSERT OR REPLACE INTO chat_owners (chat_id, handle, set_by, set_at)"
                " VALUES (?, ?, ?, ?)",
                (int(row["chat_id"]), str(row.get("handle") or ""),
                 int(row.get("set_by") or 0), str(row.get("set_at") or "")),
            )
        except Exception:
            continue


# ----------------------------------------------------------------------------
#  💾 الذاكرة الدائمة — حفظ الحالة في الريبو على GitHub
#  قاعدة البيانات بتتحوّل لملف JSON صغير (sadiq_state.json) بيتحفظ في الريبو
#  نفسه عن طريق GitHub contents API، وبيتحمّل تاني أول ما البوت يقوم.
#  أي فشل في الحفظ بيتسجل في اللوج وبس — البوت عمره ما بيقف عشان كده.
# ----------------------------------------------------------------------------
GH_API = "https://api.github.com"

_state_lock = threading.Lock()
_last_saved_blob = ""
_state_push_disabled = False


def _github_token() -> str:
    """التوكن: من الـ env الأول، ولو مش موجود من بيانات الـ checkout بتاعة Actions."""
    token = _env("GITHUB_TOKEN") or _env("GH_TOKEN") or _env("GITHUB_PAT")
    if token:
        return token
    # actions/checkout بيحفظ التوكن في .git/config — بنستخدمه لو الـ env فاضي.
    try:
        with open(os.path.join(_HERE, ".git", "config"), "r",
                  encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return ""
    match = re.search(r"AUTHORIZATION:\s*basic\s+(\S+)", text, re.IGNORECASE)
    if not match:
        return ""
    try:
        decoded = base64.b64decode(match.group(1)).decode("utf-8", "replace")
    except Exception:
        return ""
    return decoded.split(":", 1)[1].strip() if ":" in decoded else ""


def _gh_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "sadiq-bot",
    }


def _gh_url() -> str:
    return f"{GH_API}/repos/{GITHUB_REPOSITORY}/contents/{STATE_REPO_PATH.lstrip('/')}"


def _usage_cutoff() -> str:
    days = max(1, USAGE_KEEP_DAYS)
    return (datetime.now(CAIRO_TZ) - timedelta(days=days)).strftime("%Y-%m-%d")


def _state_prune() -> None:
    """بينضف قاعدة البيانات قبل الحفظ: أيام قديمة، رسايل زيادة، مستخدمين قدام."""
    with _db_lock:
        conn = db_connect()
        try:
            conn.execute("DELETE FROM usage WHERE day < ?", (_usage_cutoff(),))
            conn.execute("DELETE FROM model_usage WHERE day < ?", (_usage_cutoff(),))
            # ذاكرة كل مستخدم: 10 حاجات بالكتير
            conn.execute(
                "DELETE FROM memory_items WHERE id NOT IN ("
                " SELECT id FROM ("
                "  SELECT id, ROW_NUMBER() OVER (PARTITION BY chat_id ORDER BY id DESC) AS rn"
                "  FROM memory_items"
                " ) WHERE rn <= ?)",
                (MEMORY_PER_USER,),
            )
            conn.execute(
                "DELETE FROM memory_items WHERE chat_id IN ("
                " SELECT chat_id FROM memory_items GROUP BY chat_id"
                " ORDER BY MAX(id) DESC LIMIT -1 OFFSET ?)",
                (max(1, MAX_STORED_CHATS),),
            )
            # كل شات: نسيب آخر HISTORY_STORE_LIMIT رسالة بس
            conn.execute(
                "DELETE FROM history WHERE id NOT IN ("
                " SELECT id FROM ("
                "  SELECT id, ROW_NUMBER() OVER (PARTITION BY chat_id ORDER BY id DESC) AS rn"
                "  FROM history"
                " ) WHERE rn <= ?)",
                (max(1, HISTORY_STORE_LIMIT),),
            )
            # أقدم المستخدمين: نشيلهم لو عدّينا الحد
            conn.execute(
                "DELETE FROM history WHERE chat_id IN ("
                " SELECT chat_id FROM history GROUP BY chat_id"
                " ORDER BY MAX(id) DESC LIMIT -1 OFFSET ?)",
                (max(1, MAX_STORED_CHATS),),
            )
            conn.commit()
        finally:
            conn.close()


def _state_snapshot() -> dict:
    with _db_lock:
        conn = db_connect()
        try:
            usage = conn.execute(
                "SELECT chat_id, day, text_count, image_count FROM usage ORDER BY chat_id"
            ).fetchall()
            history = conn.execute(
                "SELECT chat_id, role, content, created_at FROM history ORDER BY id"
            ).fetchall()
        finally:
            conn.close()
    return {
        "version": 2,
        "saved_at": datetime.now(CAIRO_TZ).isoformat(timespec="seconds"),
        **_state_extra_tables(),
        "usage": [
            {
                "chat_id": int(row["chat_id"]),
                "day": row["day"],
                "text_count": int(row["text_count"]),
                "image_count": int(row["image_count"]),
            }
            for row in usage
        ],
        "history": [
            {
                "chat_id": int(row["chat_id"]),
                "role": row["role"],
                "content": (row["content"] or "")[:MAX_STORED_CHARS],
                "created_at": row["created_at"],
            }
            for row in history
        ],
    }


def _state_trim(payload: dict) -> dict:
    """لو الملف كبر أكتر من الحد، نشيل أقدم المستخدمين لحد ما يصغر."""
    while len(json.dumps(payload, ensure_ascii=False)) > MAX_STATE_BYTES and payload["history"]:
        oldest = payload["history"][0]["chat_id"]
        payload["history"] = [r for r in payload["history"] if r["chat_id"] != oldest]
        payload["usage"] = [u for u in payload["usage"] if u["chat_id"] != oldest]
    return payload


def _state_key() -> bytes:
    """مفتاح التشفير: STATE_SECRET أو BOT_TOKEN (موجود في Actions كسرّ بس)."""
    seed = (STATE_SECRET or BOT_TOKEN or "").encode("utf-8")
    if not seed:
        return b""
    return hashlib.sha256(b"sadiq-state-v1|" + seed).digest()


def _keystream(key: bytes, nonce: bytes, size: int) -> bytes:
    """SHA-256 في وضع العدّاد — بيطلع نفس الطول المطلوب."""
    out = bytearray()
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        counter += 1
    return bytes(out[:size])


def _state_serialize(payload: dict) -> str:
    """بيشفّر الحالة ويرجّع نص الملف اللي بيتحفظ في الريبو (الريبو عام!)."""
    key = _state_key()
    if not key:
        return ""
    plain = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    nonce = os.urandom(16)
    cipher = bytes(a ^ b for a, b in zip(plain, _keystream(key, nonce, len(plain))))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()
    return json.dumps({"enc": "v1",
                       "data": base64.b64encode(nonce + cipher + tag).decode("ascii")})


def _state_deserialize(text: str) -> Optional[dict]:
    """بيفك تشفير ملف الحالة. بيرجع None لو الملف مش مقروء أو المفتاح اتغير."""
    try:
        envelope = json.loads(text)
    except Exception:
        return None
    if not isinstance(envelope, dict):
        return None
    if "enc" not in envelope:
        # ملف قديم مش مشفّر — بنقراه عادي، وأول حفظ بيبقى مشفّر
        log.warning("ملف الحالة مش مشفّر — هقراه وأحفظه مشفّر بعد كده.")
        return envelope
    key = _state_key()
    if not key:
        return None
    try:
        blob = base64.b64decode(str(envelope.get("data") or ""))
    except Exception:
        return None
    if len(blob) < 48:
        return None
    nonce, cipher, tag = blob[:16], blob[16:-32], blob[-32:]
    if not hmac.compare_digest(tag, hmac.new(key, nonce + cipher, hashlib.sha256).digest()):
        log.warning("ملف الحالة مش بيفك (المفتاح اتغير؟) — بنبدأ من الأول.")
        return None
    plain = bytes(a ^ b for a, b in zip(cipher, _keystream(key, nonce, len(cipher))))
    try:
        data = json.loads(plain.decode("utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _gh_push_sync(file_text: str) -> bool:
    """بيرفع ملف الحالة المشفّر على الريبو. بيرجع True لو نجح — وعمره ما بيرمي استثناء."""
    global _state_push_disabled

    if not GITHUB_REPOSITORY:
        log.info("GITHUB_REPOSITORY مش متسجل — الحفظ في الريبو متوقف.")
        return False
    token = _github_token()
    if not token:
        log.warning("مفيش توكن GitHub — الحفظ في الريبو متوقف (الذاكرة هتضيع مع الـ restart).")
        return False

    content_b64 = base64.b64encode(file_text.encode("utf-8")).decode("ascii")

    for attempt in (1, 2):
        try:
            with httpx.Client(timeout=30.0) as client:
                sha = ""
                got = client.get(_gh_url(), headers=_gh_headers(token),
                                 params={"ref": GITHUB_BRANCH})
                if got.status_code == 200:
                    sha = str((got.json() or {}).get("sha") or "")
                elif got.status_code in (401, 403):
                    log.warning("GitHub رفض قراءة الملف (%s) — الحفظ في الريبو متوقف.",
                                got.status_code)
                    _state_push_disabled = True
                    return False

                body = {
                    "message": "state: حفظ ذاكرة البوت",
                    "content": content_b64,
                    "branch": GITHUB_BRANCH,
                }
                if sha:
                    body["sha"] = sha
                resp = client.put(_gh_url(), headers=_gh_headers(token), json=body)

            if resp.status_code in (200, 201):
                return True
            if resp.status_code in (401, 403):
                log.warning("GitHub رفض الحفظ (%s) — الحفظ في الريبو متوقف.", resp.status_code)
                _state_push_disabled = True
                return False
            if resp.status_code in (404, 409, 422) and attempt == 1:
                # تعديل متزامن أو sha قديم: بنجيب الـ sha من جديد ونحاول مرة تانية
                log.warning("الحفظ فشل (%s) — بجرب تاني بـ sha جديد.", resp.status_code)
                time.sleep(1.0)
                continue
            log.warning("الحفظ في الريبو فشل: %s %s", resp.status_code,
                        (resp.text or "")[:200])
            return False
        except Exception as exc:
            log.warning("الحفظ في الريبو فشل (محاولة %s): %s", attempt, exc)
            if attempt == 1:
                time.sleep(1.0)

    return False


def state_save(force: bool = False) -> bool:
    """بيحفظ الحالة في الريبو. لو مفيش جديد مش بيعمل كوميت فاضي."""
    global _last_saved_blob

    if _state_push_disabled and not force:
        return False

    with _state_lock:
        try:
            _state_prune()
            payload = _state_trim(_state_snapshot())
        except Exception:
            log.exception("مش قادر أقرا الحالة من قاعدة البيانات.")
            return False

        # البصمة من غير وقت الحفظ — عشان لو مفيش جديد مانعملش كوميت فاضي
        blob = json.dumps({k: v for k, v in payload.items() if k != "saved_at"},
                          ensure_ascii=False, sort_keys=True)
        if blob == _last_saved_blob and not force:
            return True

        file_text = _state_serialize(payload)
        if not file_text:
            log.warning("مفيش مفتاح تشفير — الحفظ في الريبو متوقف.")
            return False

        ok = _gh_push_sync(file_text)
        if ok:
            _last_saved_blob = blob
            log.info("الذاكرة اتحفظت في الريبو (%s مستخدم، %s رسالة).",
                     len(payload["usage"]), len(payload["history"]))
        return ok


def _state_fetch_remote() -> Optional[str]:
    """بيجيب نص ملف الحالة من الريبو عن طريق GitHub API."""
    if not GITHUB_REPOSITORY:
        return None
    token = _github_token()
    if not token:
        return None
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(_gh_url(), headers=_gh_headers(token),
                              params={"ref": GITHUB_BRANCH})
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            content = str((resp.json() or {}).get("content") or "")
            if not content:
                return None
            return base64.b64decode(content).decode("utf-8")
    except Exception as exc:
        log.warning("مش قادر أجيب الحالة من GitHub: %s", exc)
        return None


def state_load() -> bool:
    """بيحمّل الذاكرة والعدّاد قبل ما البوت يبدأ. بيرجع True لو لقى حاجة."""
    payload = None
    text = None
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as fh:
            text = fh.read()
        log.info("لقيت ملف الحالة في الـ checkout: %s", STATE_PATH)
    except FileNotFoundError:
        text = None
    except Exception as exc:
        log.warning("ملف الحالة المحلي مش مقروء (%s) — هجرب من GitHub.", exc)
        text = None

    if text:
        payload = _state_deserialize(text)
    if payload is None:
        remote = _state_fetch_remote()
        if remote:
            payload = _state_deserialize(remote)
    if not isinstance(payload, dict):
        log.info("مفيش ذاكرة محفوظة — بنبدأ من الأول.")
        return False

    cutoff = _usage_cutoff()
    usage_rows, history_rows = [], []
    for item in payload.get("usage") or []:
        if not isinstance(item, dict) or not item.get("day"):
            continue
        try:
            if str(item["day"]) < cutoff:
                continue
            usage_rows.append((
                int(item["chat_id"]), str(item["day"]),
                int(item.get("text_count") or 0), int(item.get("image_count") or 0),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    for item in payload.get("history") or []:
        if not isinstance(item, dict) or not item.get("role"):
            continue
        try:
            history_rows.append((
                int(item["chat_id"]), str(item["role"]),
                str(item.get("content") or "")[:MAX_STORED_CHARS],
                str(item.get("created_at") or ""),
            ))
        except (KeyError, TypeError, ValueError):
            continue

    with _db_lock:
        conn = db_connect()
        try:
            conn.execute("DELETE FROM usage")
            conn.execute("DELETE FROM history")
            conn.executemany(
                "INSERT OR REPLACE INTO usage (chat_id, day, text_count, image_count)"
                " VALUES (?, ?, ?, ?)",
                usage_rows,
            )
            conn.executemany(
                "INSERT INTO history (chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                history_rows,
            )
            _state_load_extras(conn, payload)
            conn.commit()
        finally:
            conn.close()

    log.info("الذاكرة اتحمّلت: %s صف عدّاد و %s رسالة.", len(usage_rows), len(history_rows))
    return True


async def state_loop() -> None:
    """مهمة في الخلفية بتحفظ الحالة كل شوية."""
    interval = max(60, STATE_SAVE_SECONDS)
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(state_save)
        except Exception:
            log.exception("خطأ في حفظ الحالة (البوت مكمّل عادي).")


def install_signal_handlers() -> None:
    """قبل ما العملية تقف (SIGTERM من Actions)، بنحفظ الذاكرة مرة أخيرة."""
    def _on_stop(signum, frame):
        log.info("وصلت إشارة إيقاف (%s) — بحفظ الذاكرة قبل الخروج.", signum)
        try:
            state_save(force=True)
        except Exception:
            log.exception("فشل حفظ الذاكرة وقت الإيقاف.")
        logging.shutdown()
        os._exit(0)

    for name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _on_stop)
        except (ValueError, OSError):
            pass


# ----------------------------------------------------------------------------
#  الأخطاء
# ----------------------------------------------------------------------------
class ApiError(Exception):
    """خطأ من المزود، ومعاه رمز الحالة وهل ده "خلص الدور" ولا مشكلة مؤقتة."""

    def __init__(self, user_message: str, detail: str = "", status: int = 0,
                 dry: bool = False):
        super().__init__(detail or user_message)
        self.user_message = user_message
        self.detail = detail
        self.status = status
        self.dry = dry


def _error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return (resp.text or "")[:600]
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, list) and err:
            err = err[0]
        if isinstance(err, dict):
            for key in ("message", "status", "type"):
                value = err.get(key)
                if value:
                    return str(value)
    return (resp.text or "")[:600]


def _looks_daily(low: str) -> bool:
    """429 دي حصة اليوم خلصت، ولا مجرد حد الدقيقة؟"""
    if not low:
        return False
    if "per minute" in low or "per_minute" in low or "rpm" in low or "too many requests" in low:
        return False
    return ("per day" in low or "per_day" in low or "daily" in low or "rpd" in low
            or "resource_exhausted" in low or "quota" in low or "exhausted" in low
            or "billing" in low)


def _classify(status: int, detail: str, kind: str = "text") -> str:
    low = (detail or "").lower()
    if status in (401, 403) or "api key not valid" in low or "api_key_invalid" in low \
            or "unauthenticated" in low or "permission_denied" in low or "invalid authentication" in low:
        return MSG_KEY_ERROR
    if status == 429 or "resource_exhausted" in low or "quota" in low or "rate limit" in low:
        return MSG_REST if _looks_daily(low) else MSG_BUSY
    if status == 404 or "not found" in low or "does not exist" in low or "invalid model" in low:
        return MSG_MODEL
    if status >= 500:
        return MSG_SERVER
    return MSG_GENERIC


# ----------------------------------------------------------------------------
#  الاتصال بالمزود (OpenAI-compatible) — سلسلة موديلات + ستريمنج
# ----------------------------------------------------------------------------
_http: Optional[httpx.AsyncClient] = None
_send_reasoning = bool(REASONING_EFFORT)
_stream_ok = bool(ENABLE_STREAMING)


_clients: dict = {}
_active_provider = 0
_active_key = 0


def http_client() -> httpx.AsyncClient:
    """عميل لكل (مزود، مفتاح) — بنبدّل بينهم من غير ما نبني عميل كل مرة."""
    global _http
    prov = _prov()
    keys = prov["keys"]
    pi = _active_provider if 0 <= _active_provider < len(PROVIDERS) else 0
    ki = _active_key if 0 <= _active_key < len(keys) else 0
    ck = (pi, ki)
    client = _clients.get(ck)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=8.0, read=TEXT_TIMEOUT, write=30.0, pool=10.0),
            follow_redirects=True,
            headers={
                "Authorization": f"Bearer {keys[ki]}",
                "Content-Type": "application/json",
                **{k: v for k, v in (prov.get("extra_headers") or {}).items()},
            },
        )
        _clients[ck] = client
    _http = client
    return client


def _url(path: str) -> str:
    return _prov()["base_url"].rstrip("/") + "/" + path.lstrip("/")


def _error_detail_text(text: str) -> str:
    """نفس _error_detail بس من نص خام (بنستخدمها مع الستريم)."""
    try:
        data = json.loads(text)
    except Exception:
        return (text or "")[:600]
    if isinstance(data, list) and data:
        data = data[0]
    if isinstance(data, dict):
        err = data.get("error", data)
        if isinstance(err, list) and err:
            err = err[0]
        if isinstance(err, dict):
            for key in ("message", "status", "type"):
                value = err.get(key)
                if value:
                    return str(value)
    return (text or "")[:600]


async def _post(path: str, payload: dict, timeout: float, kind: str) -> dict:
    """POST للمزود، مع إعادة محاولة قصيرة على 429 و 5xx بس.

    3 محاولات إجمالًا: بعد الأولى نستنى 1.5 ثانية، وبعد التانية 4 ثواني.
    أخطاء 4xx التانية (مفتاح غلط، موديل مش موجود…) مش بنعيدها خالص.
    """
    attempts = len(RETRY_DELAYS) + 1
    resp: Optional[httpx.Response] = None

    for attempt in range(attempts):
        try:
            resp = await http_client().post(_url(path), json=payload, timeout=timeout)
        except httpx.TimeoutException:
            raise ApiError(MSG_NETWORK, "timeout")
        except httpx.HTTPError as exc:
            raise ApiError(MSG_NETWORK, f"http error: {exc}")

        transient = resp.status_code == 429 or 500 <= resp.status_code < 600
        if transient and attempt < attempts - 1:
            delay = RETRY_DELAYS[attempt]
            log.warning(
                "%s %s -> %s (محاولة %s/%s) — هستنى %.1f ثانية وأجرب تاني.",
                path, payload.get("model"), resp.status_code, attempt + 1, attempts, delay,
            )
            await asyncio.sleep(delay)
            continue
        break

    if resp is None:
        raise ApiError(MSG_NETWORK, "no response from provider")

    if resp.status_code >= 400:
        detail = _error_detail(resp)
        log.warning("%s %s -> %s | %s", path, payload.get("model"), resp.status_code, detail[:400])
        raise ApiError(_classify(resp.status_code, detail, kind), detail, resp.status_code)

    try:
        return resp.json()
    except Exception:
        snippet = (resp.text or "")[:160].replace("\n", " ")
        raise ApiError(MSG_SERVER,
                       "invalid json (HTTP %s) %s" % (resp.status_code, snippet))


def _extract_text(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") in ("text", "output_text"):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
                elif isinstance(text, dict) and isinstance(text.get("value"), str):
                    parts.append(text["value"])
        return "\n".join(parts).strip()
    return ""


def _delta_text(obj: dict) -> str:
    """بيقرى حتة نص من حدث ستريم."""
    try:
        choices = obj.get("choices") or []
        if not choices:
            return ""
        delta = choices[0].get("delta") or {}
        content = delta.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(part.get("text", "") for part in content if isinstance(part, dict))
    except Exception:
        return ""
    return ""


async def _post_stream(path: str, payload: dict, timeout: float, kind: str):
    """بيجيب الرد حتت حتت (SSE). بيرمي ApiError لو فشل قبل ما يبدأ."""
    body = dict(payload)
    body["stream"] = True
    try:
        async with http_client().stream("POST", _url(path), json=body, timeout=timeout) as resp:
            if resp.status_code >= 400:
                raw = (await resp.aread()).decode("utf-8", "replace")
                detail = _error_detail_text(raw)
                log.warning("%s %s -> %s | %s", path, payload.get("model"),
                            resp.status_code, detail[:300])
                raise ApiError(_classify(resp.status_code, detail, kind), detail, resp.status_code)
            async for line in resp.aiter_lines():
                if not line:
                    continue
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except Exception:
                    continue
                piece = _delta_text(obj)
                if piece:
                    yield piece
    except ApiError:
        raise
    except httpx.TimeoutException:
        raise ApiError(MSG_NETWORK, "timeout")
    except Exception as exc:      # أي مشكلة في القناة نفسها
        raise ApiError(MSG_NETWORK, f"stream error: {exc}")


async def _call_once(model: str, payload: dict, on_delta) -> str:
    """نداء واحد لموديل واحد. بيرجع النص الكامل."""
    global _stream_ok

    async def _plain() -> str:
        """الطريقة العادية (من غير ستريم)."""
        data = await _post("chat/completions", payload, TEXT_TIMEOUT, "text")
        text = _extract_text(data)
        if not text.strip():
            raise ApiError(MSG_GENERIC, "empty reply from provider")
        if on_delta is not None:
            try:
                await on_delta(text)
            except Exception:
                pass
        return text

    if on_delta is None or not _stream_ok:
        return await _plain()

    text = ""
    try:
        async for piece in _post_stream("chat/completions", payload, TEXT_TIMEOUT, "text"):
            text += piece
            try:
                await on_delta(text)
            except Exception:
                pass            # مشكلة في العرض مش في الرد نفسه
        if text.strip():
            return text
        raise ApiError(MSG_GENERIC, "empty stream", 0)
    except ApiError as exc:
        if text.strip() and exc.status not in (401, 403, 429):
            log.warning("الستريم اتقطع بعد %s حرف — بكمّل باللي وصل.", len(text))
            return text
        if exc.status in (400, 404, 405, 422, 501):
            _stream_ok = False
            log.info("الستريم مش مدعوم (%s) — برجع للطريقة العادية.", exc.status)
            return await _plain()
        raise
    except Exception as exc:
        # أي مشكلة تانية في القناة: الرد نفسه ميتكسرش عشانها
        log.warning("الستريم وقع (%s) — بكمّل بالطريقة العادية.", exc)
        if text.strip():
            return text
        return await _plain()


RETRYABLE_STATUS = (0, 408, 429, 500, 502, 503, 504)   # 0 = نت/تايم أوت


def _retryable(exc: ApiError) -> bool:
    """هل الخطأ ده يستاهل نحاول تاني (أو نجرب موديل تاني)؟"""
    if exc.status in RETRYABLE_STATUS:
        return True
    low = (exc.detail or "").lower()
    return any(word in low for word in (
        "timeout", "http error", "stream error", "resource_exhausted", "overloaded",
        "unavailable", "quota", "rate limit", "connection", "temporarily"))


def any_models_available() -> bool:
    """هل فيه أي موديل فاضي عند أي مزود؟ (مش المزود الأول بس)"""
    return any(available_models_for(pi, ki)
               for pi in range(len(PROVIDERS))
               for ki in range(len(PROVIDERS[pi]["keys"])))


async def _run_models(messages: list, on_delta=None, max_tokens: int = 0) -> str:
    """بيجرب كل المزودين وكل موديلاتهم بالترتيب.

    قاعدة واحدة: مفيش وقوف. أي فشل في موديل بينقلنا للي بعده، وأي مفتاح
    مرفوض بينقلنا للمزود اللي بعده. الخطأ بيوصل للمستخدم بس لما كل حاجة تفشل.
    """
    global _send_reasoning, _active_key, _active_provider

    if not PROVIDERS:
        raise ApiError(MSG_REST, "no provider configured", 0, dry=True)

    last: Optional[ApiError] = None
    _TRACE.clear()
    deadline = time.monotonic() + max(5, REPLY_BUDGET_SECONDS)
    # دورتين كاملتين على كل المزودين قبل ما نستسلم، وفي سقف زمني صارم
    # عشان المستخدم ميقعدش يستنى دقيقتين من غير رد.
    for sweep in range(2):
        if sweep:
            if time.monotonic() >= deadline:
                break
            log.info("كل المزودين فشلوا — بستنى 3 ثواني وبلف عليهم تاني.")
            await asyncio.sleep(3.0)
        for prov_index in range(len(PROVIDERS)):
            _active_provider = prov_index
            provider = PROVIDERS[prov_index]
            limit = int(provider.get("limit") or MODEL_DAILY_LIMIT)
            dead_provider = False
            for model in provider["models"]:
                if dead_provider or time.monotonic() >= deadline:
                    break
                for key_index in range(len(provider["keys"])):
                    _active_key = key_index
                    if model_count(model) >= limit:
                        _TRACE.append("%s/%s:skip" % (
                            provider["name"], model.rsplit("/", 1)[-1]))
                        continue
                    for attempt in range(max(1, ATTEMPTS_PER_MODEL)):
                        if time.monotonic() >= deadline:
                            break
                        payload = {"model": model, "messages": messages, "temperature": 0.85}
                        if max_tokens:
                            payload["max_tokens"] = max_tokens
                        wants_reasoning = (model == HELIUM_MODEL or "gpt-oss" in model)
                        if wants_reasoning and _send_reasoning:
                            payload["reasoning_effort"] = (
                                "low" if "gpt-oss" in model else REASONING_EFFORT)
                        try:
                            text = await _call_once(model, payload, on_delta)
                            model_bump(model)
                            log.info("رد من %s/%s (محاولة %s، %s/%s النهارده).",
                                     provider["name"], model, attempt + 1,
                                     model_count(model), limit)
                            return text
                        except ApiError as exc:
                            last = exc
                        except Exception as exc:      # أي حاجة تانية: بنكمل، مش بنقف
                            last = ApiError(MSG_GENERIC, "%s: %s" % (type(exc).__name__, exc), 0)
                        _TRACE.append("%s/%s:%s" % (
                            provider["name"], model.rsplit("/", 1)[-1], last.status))
                        low = (last.detail or "").lower()
                        # الموديل رفض reasoning_effort؟ نشيلها ونعيد المحاولة
                        if "reasoning_effort" in payload and "reasoning" in low:
                            _send_reasoning = False
                            payload.pop("reasoning_effort", None)
                            continue
                        if last.status in (401, 403):
                            for _m in provider["models"]:
                                model_mark_dry(_m)
                            log.warning("مفاتيح %s مرفوضة (%s) — بنروح للمزود اللي بعده.",
                                        provider["name"], last.status)
                            dead_provider = True
                            break
                        if last.status == 429:
                            if _looks_daily(low):
                                model_mark_dry(model)
                                log.warning("موديل %s خلص دوره النهارده — بجرب اللي بعده.", model)
                                break
                            if attempt + 1 < max(1, ATTEMPTS_PER_MODEL):
                                log.warning("موديل %s مزحوم (حد الدقيقة) — بستنى وأعيد.", model)
                                await asyncio.sleep(3.0)
                                continue
                            break
                        if last.status in (400, 404) and ("model" in low or "not found" in low
                                                          or "not supported" in low):
                            model_mark_dry(model)
                            log.warning("موديل %s مش متاح — بجرب اللي بعده.", model)
                            break
                        if _retryable(last):
                            log.warning("موديل %s فشل (%s) محاولة %s/%s — بجرب تاني/اللي بعده.",
                                        model, last.status, attempt + 1, ATTEMPTS_PER_MODEL)
                            if attempt + 1 < max(1, ATTEMPTS_PER_MODEL):
                                await asyncio.sleep(0.8 * (attempt + 1))
                            continue
                        log.warning("موديل %s رفض الطلب (%s): %s — بجرب اللي بعده.",
                                    model, last.status, (last.detail or "")[:120])
                        break

    detail = last.detail if last else "all models are at their daily limit"
    status = last.status if last else 429
    dry = bool(last is None or last.status == 429 or last.dry)
    err = ApiError(MSG_REST if dry else MSG_GENERIC, detail, status, dry=dry)
    err.trace = " · ".join(_TRACE[-12:])
    raise err


def reply_failure_text(exc: ApiError) -> str:
    """اللي المستخدم بيشوفه لما الرد يفشل: رسالة صريحة قصيرة، مش جملة معلقة."""
    if getattr(exc, "dry", False):
        return MSG_REST
    return MSG_BUSY


# ----------------------------------------------------------------------------
#  بحث في النت (اختياري) — بيشتغل بس لو TAVILY_API_KEY موجود
# ----------------------------------------------------------------------------
_SEARCH_HINTS = ("سعر", "اسعار", "أسعار", "بكام", "دولار", "يورو", "أخبار", "اخبار",
                 "نتيجة", "نتايج", "مباراة", "ماتش", "الدوري", "طقس", "بورصة", "سهم",
                 "عمله", "عملة", "استقالة", "قرار جديد", "آخر حاجة", "اخر حاجة")


def needs_search(text: str) -> bool:
    """هل السؤال شكله محتاج معلومة حديثة من النت؟"""
    low = normalize_ar(text or "").lower()
    return any(normalize_ar(hint).lower() in low for hint in _SEARCH_HINTS)


async def web_search(query: str) -> str:
    """بترجع ملخص نتايج البحث، أو نص فاضي لو مش متاح."""
    if not TAVILY_API_KEY:
        return ""
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {TAVILY_API_KEY}",
                         "Content-Type": "application/json"},
                json={"query": (query or "")[:400], "max_results": 4,
                      "search_depth": "basic", "topic": "general"},
            )
        if resp.status_code != 200:
            log.warning("البحث رجع %s — هكمّل من غير نت.", resp.status_code)
            return ""
        data = resp.json()
    except Exception as exc:
        log.warning("البحث فشل (%s) — هكمّل من غير نت.", exc)
        return ""

    lines = []
    answer = str(data.get("answer") or "").strip()
    if answer:
        lines.append("خلاصة: " + answer[:400])
    for item in (data.get("results") or [])[:4]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        content = str(item.get("content") or "").strip().replace("\n", " ")
        url = str(item.get("url") or "").strip()
        if content:
            lines.append(f"- {title}: {content[:400]} ({url})")
    return "\n".join(lines)[:2000]


# ----------------------------------------------------------------------------
#  بناء البرومبت: هيدر بالتاريخ والوقت + طول الرد + اللي فاكره عن المستخدم
# ----------------------------------------------------------------------------
def _arabic_clock(now: datetime) -> str:
    hour = now.hour % 12 or 12
    return f"{hour}:{now.minute:02d} {'ص' if now.hour < 12 else 'م'}"


def prompt_header(chat_id: int) -> str:
    """سطر واحد بس: التاريخ والساعة بتوقيت المستخدم."""
    name = get_settings(chat_id).get("tz") or DEFAULT_TZ
    try:
        tz = ZoneInfo(name)
    except Exception:
        tz, name = CAIRO_TZ, DEFAULT_TZ
    now = datetime.now(tz)
    return (f"دلوقتي عند اللي بيكلمك: {AR_DAYS[now.weekday()]} {now.day} "
            f"{AR_MONTHS[now.month - 1]} {now.year}، الساعة {_arabic_clock(now)} "
            f"({tz_label(name)}). لو سألك عن التاريخ أو الوقت استخدم ده. "
            f"متقولش التاريخ ولا الساعة من نفسك، ولا تفتتح الرد بيهم.")

def profile_line(chat_id: int) -> str:
    """سطر عن اللي بيكلمك — ومن غير اختراع اسم لو مش معروف، وبيطابق صيغة النوع."""
    st = get_settings(chat_id)
    fem = st["gender"] == "f"
    bits = []
    if st["name"]:
        if st["gender"]:
            bits.append(("اسمها " if fem else "اسمه ") + st["name"])
        else:
            bits.append("الاسم: " + st["name"])
    if st["gender"]:
        bits.append("بنت" if fem else "ولد")
    if st["age"]:
        if st["gender"] == "m":
            bits.append("عنده " + str(st["age"]) + " سنة")
        elif fem:
            bits.append("عندها " + str(st["age"]) + " سنة")
        else:
            bits.append(str(st["age"]) + " سنة")
    if not bits:
        return ("اسم اللي بيكلمك مش معروف: متخاطبوش باسم خالص، ومتخترعش اسم، "
                "ومتسألوش اسمه ولا نوعه. لو نوعه مش معروف، استخدم صيغة محايدة "
                "قد الإمكان بدل ما تفترض.")
    if fem:
        tail = "كلّمها بصيغة المؤنث. كلمها على الأساس ده، ومتكررش اسمها في كل رسالة."
    elif st["gender"] == "m":
        tail = "كلّمه بصيغة المذكر. كلمه على الأساس ده، ومتكررش اسمه في كل رسالة."
    else:
        tail = "كلمه على الأساس ده، ومتكررش اسمه في كل رسالة، ومتفترضش نوعه."
    return "اللي بيكلمك: " + "، ".join(bits) + ". " + tail

def build_messages(chat_id: int, user_text: str, *, reply_context: str = "",
                   image_data_url: str = "", audio_b64: str = "",
                   audio_fmt: str = "wav", search_block: str = "") -> list:
    st = get_settings(chat_id)
    system_lines = [
        SYSTEM_PROMPT.strip(),
        prompt_header(chat_id),
        MSG_LENGTH_HINT.get(st["length"], MSG_LENGTH_HINT[DEFAULT_LENGTH]),
        profile_line(chat_id),
    ]
    facts = [item["content"] for item in memory_list(chat_id)]
    if facts:
        system_lines.append(
            "حاجات فاكرها عن اللي بيكلمك (استخدمها لو ليها لازمة، ومتقولهاش كلها):\n"
            + "\n".join("- " + fact for fact in facts)
        )
    if search_block:
        system_lines.append(
            "نتايج بحث حديثة من النت (استخدمها، وقول إنها من بحث، ومتخترعش غيرها):\n"
            + search_block
        )
    messages = [{"role": "system", "content": "\n\n".join(system_lines)}]
    messages.extend(history_get(chat_id))

    content = user_text
    if reply_context:
        content = f"(بيرد على رسالة قديمة: «{reply_context[:400]}»)\n\n{user_text}"

    if audio_b64:
        messages.append({"role": "user", "content": [
            {"type": "text", "text": content or "اسمع الرسالة الصوتية دي ورد عليها."},
            {"type": "input_audio", "input_audio": {"data": audio_b64, "format": audio_fmt}},
        ]})
    elif image_data_url:
        messages.append({"role": "user", "content": [
            {"type": "text", "text": content or "شوف الصورة دي وقوللي فيها إيه."},
            {"type": "image_url", "image_url": {"url": image_data_url}},
        ]})
    else:
        messages.append({"role": "user", "content": content})
    return messages


async def ask_text(chat_id: int, user_text: str, *, reply_context: str = "",
                   on_delta=None, search_block: str = "") -> str:
    """بيرد على رسالة نصية، ومعاه ذاكرة الشات وإعداداته."""
    messages = build_messages(chat_id, user_text, reply_context=reply_context,
                              search_block=search_block)
    cap = MAX_TOKENS.get(get_settings(chat_id)["length"], MAX_TOKENS[DEFAULT_LENGTH])
    reply = await _run_models(messages, on_delta, max_tokens=cap)
    history_add(chat_id, "user", user_text)
    history_add(chat_id, "assistant", reply)
    return reply


async def ask_photo(chat_id: int, caption: str, data_url: str, *, on_delta=None) -> str:
    """بيشوف صورة ويرد عليها."""
    text = (caption or "").strip() or "شوف الصورة دي وقوللي فيها إيه."
    messages = build_messages(chat_id, text, image_data_url=data_url)
    cap = MAX_TOKENS.get(get_settings(chat_id)["length"], MAX_TOKENS[DEFAULT_LENGTH])
    reply = await _run_models(messages, on_delta, max_tokens=cap)
    history_add(chat_id, "user", "[صورة] " + (caption or "").strip())
    history_add(chat_id, "assistant", reply)
    return reply


async def ask_audio(chat_id: int, caption: str, audio_b64: str, *,
                    audio_fmt: str = "wav", on_delta=None) -> str:
    """بيسمع رسالة صوتية ويرد عليها."""
    text = (caption or "").strip() or "اسمع الرسالة الصوتية دي ورد عليها."
    messages = build_messages(chat_id, text, audio_b64=audio_b64, audio_fmt=audio_fmt)
    cap = MAX_TOKENS.get(get_settings(chat_id)["length"], MAX_TOKENS[DEFAULT_LENGTH])
    reply = await _run_models(messages, on_delta, max_tokens=cap)
    history_add(chat_id, "user", "[رسالة صوتية] " + (caption or "").strip())
    history_add(chat_id, "assistant", reply)
    return reply


# ----------------------------------------------------------------------------
#  أدوات نصية
# ----------------------------------------------------------------------------
def split_message(text: str, limit: int = MAX_TELEGRAM_CHARS) -> list:
    """بيقسم الرد الطويل لأجزاء أقل من حد تليجرام (4096)."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    chunks, current = [], ""
    for block in text.split("\n"):
        while len(block) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(block[:limit])
            block = block[limit:]
        if not current:
            current = block
        elif len(current) + 1 + len(block) <= limit:
            current += "\n" + block
        else:
            chunks.append(current)
            current = block
    if current:
        chunks.append(current)
    return chunks


_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي",
                         "ؤ": "و", "ة": "ه", "ـ": ""})
# التشكيل (فتحة، شدة، تنوين ...) بيتشال عشان «صمّم» تساوي «صمم»
_AR_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")


def normalize_ar(text: str) -> str:
    return _AR_DIACRITICS.sub("", text or "").translate(_AR_MAP).strip()


def looks_like_image_request(text: str) -> bool:
    normalized = normalize_ar(text).lower()
    if normalized.startswith("/image"):
        return True
    if normalized.startswith("ارسم") or normalized.startswith("ارسملي"):
        return True
    if normalized.startswith("صمم") or normalized.startswith("اعمل") or normalized.startswith("صورلي"):
        return "صور" in normalized[:30]
    return False


# ----------------------------------------------------------------------------
#  الرد بيظهر حرف حرف + الرياكشن + عدّاد الأيام
# ----------------------------------------------------------------------------
class DraftStream:
    """بيكتب الرد في الشات حرف حرف عن طريق sendMessageDraft.

    أول حتة بتتبعت على طول (عشان المستخدم يشوف حاجة بسرعة)، وبعد كده
    التحديث بيتظبط شوية عشان منغرقش تليجرام. أي خطأ بيقفل الستريمنج
    والرد نفسه بيكمّل عادي في الآخر.
    """

    def __init__(self, message: Message):
        self.bot = message.bot
        self.chat_id = message.chat.id
        self.draft_id = message.message_id or random.randint(1, 2000000000)
        self.enabled = bool(ENABLE_STREAMING) and hasattr(self.bot, "send_message_draft")
        self.first_at: Optional[float] = None
        self._last_len = 0
        self._last_at = 0.0

    async def __call__(self, text: str) -> None:
        if not self.enabled or not text:
            return
        now = time.monotonic()
        if self.first_at is None:
            self.first_at = now
        elif len(text) - self._last_len < 24 and now - self._last_at < 1.2:
            return
        self._last_len = len(text)
        self._last_at = now
        try:
            await self.bot.send_message_draft(
                chat_id=self.chat_id, draft_id=self.draft_id,
                text=text[:MAX_TELEGRAM_CHARS],
            )
        except Exception as exc:
            self.enabled = False
            log.info("sendMessageDraft مش شغال (%s) — الرد هيكمّل عادي.", exc)


_REACTION_RULES = [
    (("صباح الخير", "صباح", "السلام عليكم", "ازيك", "إزيك", "هاي", "اهلا", "أهلا", "hello"), "👋"),
    (("شكرا", "شكرًا", "تسلم", "ربنا يخليك", "thanks"), "❤️"),
    (("تعبان", "زعلان", "مخنوق", "مكتئب", "وحيد", "مش قادر", "حزين", "ضايق"), "🫂"),
    (("غبي", "حمار", "كلب", "تافه", "خرا", "اسكت"), "😐"),
    (("ههه", "ضحك", "كوميدي", "جامد"), "😄"),
    (("؟", "?", "ازاي", "إزاي", "ليه", "هل "), "🤔"),
    (("مشكلة", "مش عارف أعمل", "محتار", "ورطة"), "🤝"),
    (("يلا", "تمام", "ماشي", "خلاص", "اوكي", "أوكي"), "👌"),
]


def pick_reaction(text: str, is_photo: bool = False) -> str:
    if is_photo:
        return "👀"
    low = normalize_ar(text or "").lower()
    if not low:
        return ""
    for words, emoji in _REACTION_RULES:
        for word in words:
            if normalize_ar(word).lower() in low:
                return emoji
    return ""


async def react(message: Message, text: str, is_photo: bool = False) -> None:
    """رياكشن صغير على رسالة المستخدم — لو مش مسموح بنسكت."""
    if not ENABLE_REACTIONS:
        return
    emoji = pick_reaction(text, is_photo)
    if not emoji:
        return
    try:
        await message.bot.set_message_reaction(
            chat_id=message.chat.id, message_id=message.message_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
        )
    except Exception as exc:
        log.info("الرياكشن مش شغال: %s", exc)


_FACT_STARTS = ("اسمي", "انا اسمي", "أنا اسمي", "انا من", "أنا من", "انا ساكن", "أنا ساكن",
                "ساكن", "بشتغل", "بدرس", "بذاكر", "عندي", "مراتي", "جوزي", "ابني", "بنتي",
                "أمي", "امي", "أبويا", "ابويا", "بحب", "مش بحب", "بكره")


def extract_fact(text: str) -> str:
    """بيطلّع معلومة عن المستخدم من كلامه — من غير أي طلب للموديل."""
    clean = (text or "").strip()
    if not (8 <= len(clean) <= 200) or clean.startswith("/"):
        return ""
    low = normalize_ar(clean).lower()
    for marker in _FACT_STARTS:
        if low.startswith(normalize_ar(marker).lower()):
            return clean
    return ""


# --- جروبات: أدب ومساعدة، ومن غير تدخل -------------------------------------
BOT_USERNAME = ""

# كلام ساقط أو سبّ صريح: بيتشال على طول
_PROFANITY = ("كسم", "كس ام", "شرموط", "عرص", "خول", "متناك", "نيك", "طيز", "خرا",
              "يلعن", "لعنة", "زبالة", "fuck", "shit", "bitch", "asshole")
# شتيمة بتبقى شتيمة لما تكون في وش حد ("يا ...") — عشان منمسحش كلام عادي
_PROFANITY_VOCATIVE = ("كلب", "حيوان", "خنزير", "حقير", "تافه", "قذر", "وسخ", "غبي",
                       "اهبل", "أهبل", "معتوه", "حمار")
_FIX_HINTS = ("صحح", "صحّح", "صححلي", "صحّحلي", "correct")
_DELETE_HINTS = ("امسح", "إمسح", "امسحو", "مسح الرسالة", "امسح دي", "امسح ده",
                 "بلّغ", "بلغ", "report", "delete")
_SUPPORT_ASKS = ("مشكلة في البوت", "مش شغال", "عايز اكلم", "عايز أكلم", "محتاج مساعدة",
                 "محتاج مساعده", "شكوى", "مش فاهم حاجة", "محتاج حد")

OWNER_HANDLE = "sadamaony"
_owner_handle_cache: dict = {}


async def chat_owner_handle(bot_instance, chat_id: int) -> str:
    """مين مسؤول الشات: اللي اتحدد بـ /setowner، وإلا الـ creator."""
    stored = get_chat_owner(chat_id)
    if stored:
        return stored
    if chat_id in _owner_handle_cache:
        return _owner_handle_cache[chat_id]
    handle = ""
    try:
        admins = await bot_instance.get_chat_administrators(chat_id=chat_id)
        creator = None
        for member in admins or []:
            if str(getattr(member, "status", "")) == "creator":
                creator = member
                break
        user = getattr(creator, "user", None) if creator is not None else None
        if user is not None:
            handle = str(getattr(user, "username", "") or "")
    except Exception as exc:
        log.info("مش قادر أجيب أدمنية الشات %s: %s", chat_id, exc)
        handle = ""
    _owner_handle_cache[chat_id] = handle
    return handle


async def group_support_hint(bot_instance, chat_id: int) -> str:
    """مين يكلمه لو البوت مش قادر يساعد؟ صاحب الشات، ولو مش معروف صدام."""
    try:
        handle = await chat_owner_handle(bot_instance, chat_id)
    except Exception:
        handle = ""
    if handle:
        return "\n\nولو محتاج حد من الفريق، كلم صاحب الجروب: @" + handle
    return "\n\nولو محتاج حد من الفريق بنفسه، كلم المهندس صدام: @" + OWNER_HANDLE
_admin_cache: dict = {}


def is_group(message: Message) -> bool:
    chat = getattr(message, "chat", None)
    return str(getattr(chat, "type", "private")) in ("group", "supergroup", "channel")


def has_profanity(text: str) -> bool:
    low = normalize_ar(text or "").lower()
    if any(normalize_ar(word).lower() in low for word in _PROFANITY):
        return True
    # "يا كلب" / "يا حمار" — الشتيمة اللي في وش حد
    for word in _PROFANITY_VOCATIVE:
        if re.search(r"(^|\s)يا\s+" + re.escape(normalize_ar(word).lower()), low):
            return True
    return False


def is_delete_request(text: str) -> bool:
    low = normalize_ar(text or "").lower()
    return any(normalize_ar(word).lower() in low for word in _DELETE_HINTS)


def asks_for_help(text: str) -> bool:
    low = normalize_ar(text or "").lower()
    return any(normalize_ar(word).lower() in low for word in _SUPPORT_ASKS)


async def bot_is_admin(bot_instance, chat_id: int) -> bool:
    """هل البوت أدمن في الجروب ده؟ (بنسأل مرة واحدة وبنفتكر)"""
    if chat_id in _admin_cache:
        return _admin_cache[chat_id]
    try:
        member = await bot_instance.get_chat_member(chat_id=chat_id,
                                                    user_id=getattr(bot_instance, "id", 0))
        status = str(getattr(member, "status", ""))
        allowed = status in ("administrator", "creator")
    except Exception:
        allowed = False
    _admin_cache[chat_id] = allowed
    return allowed


async def moderate(bot_instance, chat_id: int, target) -> bool:
    """بيمسح رسالة — لو البوت أدمن بس. بيرجع True لو اتمسحت."""
    try:
        if not await bot_is_admin(bot_instance, chat_id):
            return False
        await target.delete()
        log.info("مسحت رسالة في الشات %s", chat_id)
        return True
    except Exception as exc:
        log.info("مش قادر أمسح الرسالة: %s", exc)
        return False


def mentions_bot(message: Message) -> bool:
    """هل الرسالة بتذكر البوت أو بترد على رسالة منه؟"""
    if not BOT_USERNAME:
        return False
    text = (message.text or message.caption or "")
    if ("@" + BOT_USERNAME).lower() in text.lower():
        return True
    replied = getattr(message, "reply_to_message", None)
    author = getattr(replied, "from_user", None) if replied is not None else None
    return bool(author is not None
                and str(getattr(author, "username", "") or "").lower() == BOT_USERNAME.lower())


def strip_mention(text: str) -> str:
    if not BOT_USERNAME:
        return (text or "").strip()
    return re.sub(r"@" + re.escape(BOT_USERNAME), "", text or "",
                  flags=re.IGNORECASE).strip()


def is_fix_request(text: str) -> bool:
    low = normalize_ar(text or "").lower()
    return any(normalize_ar(hint).lower() in low for hint in _FIX_HINTS)


# --- التعريف أول مرة --------------------------------------------------------
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NAME_STOP = {"ولد", "بنت", "سنه", "سنة", "عندي", "من", "في", "مش", "عايز", "حابب",
              "اسمي", "انا", "أنا", "بس", "كده", "يعني"}
_SKIP_WORDS = ("سيبها", "سبها", "مش عايز", "مش عاوز", "مش حابب", "متسألنيش",
               "بلاش", "مش هقول", "مش مهم")


def should_ask_onboarding(chat_id: int) -> bool:
    if not ENABLE_ONBOARDING:
        return False
    st = get_settings(chat_id)
    return not st["onboarded"] and not st["asked_onboarding"]


def mark_onboarding_asked(chat_id: int) -> None:
    set_setting(chat_id, asked_onboarding=1)


def parse_profile(text: str) -> dict:
    """بيطلّع الاسم/النوع/السن من رد المستخدم — بحذر، ومش بيخمّن."""
    found = {}
    low = normalize_ar(text or "").translate(_AR_DIGITS).lower()
    # بنقسّم لكلمات، وبنحسب "وولد" زي "ولد" (من غير ما نلمس الكلمة نفسها)
    male_words = {"ولد", "راجل", "ذكر", "رجل"}
    female_words = {"بنت", "ست", "انثي", "مرا", "مراه"}
    for token in re.split(r"[\s،,.!؟:؛]+", low):
        variants = {token}
        if token.startswith("و") and len(token) > 2:
            variants.add(token[1:])
        if variants & male_words:
            found["gender"] = "m"
        elif variants & female_words:
            found["gender"] = "f"
    age = re.search(r"(?<!\d)(\d{1,2})(?!\d)", low)
    if age and 10 <= int(age.group(1)) <= 99:
        found["age"] = int(age.group(1))
    name = re.search(r"(?:اسمي|انا|أنا)\s+([\u0621-\u064A]{2,15})", text or "")
    if name:
        candidate = name.group(1).strip()
        if normalize_ar(candidate).lower() not in _NAME_STOP:
            found["name"] = candidate
    return found


def handle_onboarding_reply(chat_id: int, text: str) -> bool:
    """لو المستخدم رد على سؤال التعريف، بنحفظ اللي قاله. بيرجع True لو فهمنا."""
    st = get_settings(chat_id)
    if st["onboarded"] or not st["asked_onboarding"]:
        return False
    low = normalize_ar(text or "").lower()
    if any(normalize_ar(word).lower() in low for word in _SKIP_WORDS):
        set_setting(chat_id, onboarded=1)
        return True
    found = parse_profile(text)
    if found:
        set_setting(chat_id, onboarded=1, **found)
        return True
    return False


# --- رسايل صوتية ------------------------------------------------------------
_ffmpeg_tried = False


async def _ensure_ffmpeg() -> str:
    """بيرجع مسار ffmpeg، ولو مش موجود بيحاول ينزّله مرة واحدة بس."""
    global _ffmpeg_tried
    found = shutil.which("ffmpeg")
    if found:
        return found
    if _ffmpeg_tried:
        return ""
    _ffmpeg_tried = True
    log.info("ffmpeg مش موجود — بحاول أنزّله دلوقتي.")
    for cmd in (["sudo", "apt-get", "update", "-qq"],
                ["sudo", "apt-get", "install", "-y", "-qq", "ffmpeg"]):
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(proc.wait(), timeout=180)
        except Exception:
            log.warning("خطوة تنزيل ffmpeg فشلت: %s", cmd[1], exc_info=True)
            return shutil.which("ffmpeg") or ""
    found = shutil.which("ffmpeg") or ""
    log.info("ffmpeg بعد التنزيل: %s", found or "لسه مش موجود")
    return found


async def convert_voice(raw: bytes) -> str:
    """OGG -> WAV (16k مونو) بـ ffmpeg. بيرجع base64، أو فاضي لو فشل."""
    ffmpeg = await _ensure_ffmpeg()
    if not ffmpeg:
        log.warning("ffmpeg مش موجود على السيرفر — هبعت الصوت زي ما هو.")
        return ""
    stamp = f"{os.getpid()}_{int(time.time() * 1000)}"
    tmp_in = os.path.join("/tmp", f"voice_{stamp}.ogg")
    tmp_out = os.path.join("/tmp", f"voice_{stamp}.wav")
    try:
        with open(tmp_in, "wb") as fh:
            fh.write(raw)
        process = await asyncio.create_subprocess_exec(
            ffmpeg, "-y", "-i", tmp_in, "-ac", "1", "-ar", "16000", "-f", "wav", tmp_out,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(process.wait(), timeout=60)
        if process.returncode != 0 or not os.path.exists(tmp_out):
            return ""
        with open(tmp_out, "rb") as fh:
            return base64.b64encode(fh.read()).decode("ascii")
    except Exception as exc:
        log.warning("تحويل الصوت فشل: %s", exc)
        return ""
    finally:
        for path in (tmp_in, tmp_out):
            try:
                os.remove(path)
            except OSError:
                pass


async def prepare_voice(raw: bytes) -> tuple:
    """بيرجع (base64, الصيغة).

    لو ffmpeg موجود بنحوّل لـ wav. ولو مش موجود بنبعت الأوديو زي ما هو،
    عشان الرسالة الصوتية تشتغل في أي مكان من غير ما تحتاج ffmpeg.
    """
    if not raw:
        return "", ""
    wav = await convert_voice(raw)
    if wav:
        return wav, "wav"
    log.info("مش هقدر أحوّل الصوت — هبعته زي ما هو (ogg).")
    return base64.b64encode(raw).decode("ascii"), "ogg"


# --- صاحب البوت -------------------------------------------------------------
def is_owner(message: Message) -> bool:
    """الأوامر الإدارية بتشتغل من OWNER_ID بس."""
    user = getattr(message, "from_user", None)
    user_id = int(getattr(user, "id", 0) or 0)
    return bool(OWNER_ID) and user_id == int(OWNER_ID)


def admin_stats() -> dict:
    today = datetime.now(CAIRO_TZ).strftime("%Y-%m-%d")
    quiet_before = (datetime.now(CAIRO_TZ) - timedelta(days=7)).strftime("%Y-%m-%d")
    with _db_lock:
        conn = db_connect()
        try:
            total = conn.execute("SELECT COUNT(*) AS n FROM settings").fetchone()["n"]
            subs = conn.execute(
                "SELECT COUNT(*) AS n FROM settings WHERE sub_until != '' AND sub_until >= ?",
                (today,)).fetchone()["n"]
            blocked = conn.execute(
                "SELECT COUNT(*) AS n FROM settings WHERE blocked = 1").fetchone()["n"]
            quiet = conn.execute(
                "SELECT COUNT(*) AS n FROM settings WHERE blocked = 0"
                " AND (last_seen_day = '' OR last_seen_day < ?)", (quiet_before,)).fetchone()["n"]
        finally:
            conn.close()
    return {"total": int(total), "subs": int(subs), "blocked": int(blocked),
            "quiet": int(quiet)}


def admin_find(query: str) -> list:
    query = (query or "").strip()
    if not query:
        return []
    rows = []
    with _db_lock:
        conn = db_connect()
        try:
            if query.lstrip("-").isdigit():
                rows = conn.execute(
                    "SELECT chat_id, name, sub_until, blocked, last_seen_day"
                    " FROM settings WHERE chat_id = ?", (int(query),)).fetchall()
            if not rows:
                rows = conn.execute(
                    "SELECT chat_id, name, sub_until, blocked, last_seen_day"
                    " FROM settings WHERE name LIKE ? ORDER BY chat_id LIMIT 10",
                    ("%" + query + "%",)).fetchall()
        finally:
            conn.close()
    return [dict(row) for row in rows]


def admin_grant(chat_id: int, days: int) -> str:
    today = datetime.now(CAIRO_TZ).strftime("%Y-%m-%d")
    st = get_settings(chat_id)
    base = st["sub_until"] if st["sub_until"] and st["sub_until"] >= today else today
    try:
        until = (datetime.strptime(base, "%Y-%m-%d")
                 + timedelta(days=max(1, days))).strftime("%Y-%m-%d")
    except ValueError:
        until = (datetime.now(CAIRO_TZ) + timedelta(days=max(1, days))).strftime("%Y-%m-%d")
    set_setting(chat_id, sub_until=until)
    return until


def admin_revoke(chat_id: int) -> None:
    set_setting(chat_id, sub_until="")


def streak_suffix(streak: int, is_new_day: bool) -> str:
    """سطر صغير بيظهر كل فترة، مش كل مرة."""
    if not is_new_day or streak < 3 or streak not in (3, 7, 14, 30, 50, 100):
        return ""
    return "\n\n" + MSG_STREAK.format(n=streak)


# ----------------------------------------------------------------------------
#  البوت
# ----------------------------------------------------------------------------
router = Router()


_stickers: list = []          # [(file_id, emoji)]
_stickers_loaded = False
_STICKER_RE = re.compile(r"\[ستيكر\s*([^\]]*)\]")


async def load_stickers(bot) -> None:
    """بيجيب الستيكرز من الباقات مرة واحدة عند بدء التشغيل."""
    global _stickers_loaded
    if _stickers_loaded:
        return
    _stickers_loaded = True
    for pack in STICKER_PACKS:
        try:
            sticker_set = await bot.get_sticker_set(name=pack)
        except Exception:
            log.warning("مش قادر أجيب باقة الستيكرز %s.", pack, exc_info=True)
            continue
        for sticker in getattr(sticker_set, "stickers", []) or []:
            file_id = getattr(sticker, "file_id", "")
            if file_id:
                _stickers.append((file_id, getattr(sticker, "emoji", "") or ""))
        log.info("باقة الستيكرز %s — المجموع بقى %s ستيكر.", pack, len(_stickers))
    if not _stickers:
        log.warning("مفيش ستيكرز اتحمّلت — البوت هيكمّل من غيرها.")


def pick_sticker(hint: str = "") -> str:
    """بيختار ستيكر على قد الموقف: لو الإيموجي موجود في الستيكرز بنجيب زيها."""
    if not _stickers:
        return ""
    hint = (hint or "").strip()
    if hint:
        matching = [fid for fid, emo in _stickers if emo and emo == hint]
        if matching:
            return random.choice(matching)
        matching = [fid for fid, emo in _stickers if hint and hint in (emo or "")]
        if matching:
            return random.choice(matching)
    return random.choice([fid for fid, _ in _stickers])


async def send_long(message: Message, text: str) -> None:
    sticker_hint = ""
    match = _STICKER_RE.search(text or "")
    wants_sticker = bool(match)
    if wants_sticker:
        sticker_hint = match.group(1).strip()
        text = _STICKER_RE.sub("", text).strip()
    for chunk in split_message(text):
        try:
            await message.answer(chunk)
        except TelegramForbiddenError:
            # المستخدم قافل البوت — بنعلّم عليه ونكمل
            set_setting(message.chat.id, blocked=1)
            log.info("المستخدم %s قافل البوت.", message.chat.id)
            return
    if wants_sticker:
        sticker = pick_sticker(sticker_hint)
        if sticker:
            try:
                await message.answer_sticker(sticker)
            except Exception:
                log.warning("مش قادر أبعت الستيكر.", exc_info=True)


def settings_text(chat_id: int) -> str:
    st = get_settings(chat_id)
    return ("إعداداتك:\n"
            f"🕐 التوقيت: {tz_label(st['tz'])}\n"
            f"📏 طول الرد: {dict(LENGTH_CHOICES).get(st['length'], 'عادي')}\n"
            f"☀️ رسالة الصبح: {'مفتوحة' if st['checkin'] else 'مقفولة'}\n\n"
            "دوس على أي زرار تغيّره، والتغيير بيتحفظ على طول.\n"
            "ملاحظة: رسالة الصبح بتوصل أول ما البوت يقوم بعد الساعة اللي تحبها، "
            "مش في نفس الثانية كل يوم.")


def settings_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    st = get_settings(chat_id)
    rows = [
        [InlineKeyboardButton(text="🕐 التوقيت: " + tz_label(st["tz"]), callback_data="s:tz")],
        [InlineKeyboardButton(text="📏 طول الرد: "
                              + dict(LENGTH_CHOICES).get(st["length"], "عادي"),
                              callback_data="s:len")],
        [InlineKeyboardButton(text="☀️ رسالة الصبح: "
                              + ("مفتوحة" if st["checkin"] else "مقفولة"),
                              callback_data="s:chk")],
        [InlineKeyboardButton(text="🗑 امسح كل الكلام", callback_data="s:wipe")],
        [InlineKeyboardButton(text="تم", callback_data="s:close")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def memory_text(chat_id: int) -> str:
    items = memory_list(chat_id)
    if not items:
        return MSG_MEMORY_EMPTY
    lines = ["ده اللي فاكره عنك:"]
    lines.extend("• " + item["content"][:120] for item in items)
    lines.append("")
    lines.append("دوس على أي حاجة تمسحها، أو اكتب /forget يمسح كل الكلام.")
    return "\n".join(lines)


def memory_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="🗑 " + item["content"][:32],
                                  callback_data=f"m:del:{item['id']}")]
            for item in memory_list(chat_id)]
    if rows:
        rows.append([InlineKeyboardButton(text="امسح الكلام كله", callback_data="m:all")])
    rows.append([InlineKeyboardButton(text="تم", callback_data="m:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(MSG_START)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(MSG_HELP)


@router.message(Command("usage"))
async def cmd_usage(message: Message) -> None:
    text_used, photo_used = get_usage(message.chat.id)
    lines = [
        "استخدامك النهارده:",
        f"• الرسائل: {text_used} من {DAILY_TEXT_LIMIT} "
        f"(فاضل {max(0, DAILY_TEXT_LIMIT - text_used)})",
        f"• الصور: {photo_used} من {DAILY_IMAGE_LIMIT} "
        f"(فاضل {max(0, DAILY_IMAGE_LIMIT - photo_used)})",
        "",
        "العدّاد بيبدأ من جديد بعد نص الليل بتوقيت القاهرة.",
    ]
    await message.answer("\n".join(lines))


@router.message(Command("forget"))
async def cmd_forget(message: Message) -> None:
    removed = history_clear(message.chat.id)
    memory_clear(message.chat.id)
    log.info("مسح الذاكرة للشات %s (%s رسالة).", message.chat.id, removed)
    await message.answer(MSG_FORGET)
    asyncio.create_task(asyncio.to_thread(state_save))


@router.message(Command("support"))
async def cmd_support(message: Message) -> None:
    await message.answer(MSG_SUPPORT)


@router.message(Command("settings"))
async def cmd_settings(message: Message) -> None:
    await message.answer(settings_text(message.chat.id),
                         reply_markup=settings_keyboard(message.chat.id))


@router.message(Command("memory"))
async def cmd_memory(message: Message) -> None:
    await message.answer(memory_text(message.chat.id),
                         reply_markup=memory_keyboard(message.chat.id))


@router.callback_query(F.data.startswith("s:"))
async def on_settings_cb(callback: CallbackQuery) -> None:
    action = (callback.data or "")[2:]
    chat_id = callback.message.chat.id if callback.message else callback.from_user.id

    if action == "close":
        await callback.answer()
        try:
            await callback.message.delete()
        except Exception:
            pass
        return

    st = get_settings(chat_id)
    if action == "tz":
        names = [code for code, _ in TZ_CHOICES]
        index = names.index(st["tz"]) if st["tz"] in names else 0
        set_setting(chat_id, tz=names[(index + 1) % len(names)])
        await callback.answer("التوقيت اتغير ✅")
    elif action == "len":
        names = [code for code, _ in LENGTH_CHOICES]
        index = names.index(st["length"]) if st["length"] in names else 1
        set_setting(chat_id, length=names[(index + 1) % len(names)])
        await callback.answer("طول الرد اتغير ✅")
    elif action == "chk":
        set_setting(chat_id, checkin=0 if st["checkin"] else 1)
        await callback.answer("تمام ✅")
    elif action == "wipe":
        history_clear(chat_id)
        memory_clear(chat_id)
        await callback.answer("مسحت كل حاجة ✅")
        asyncio.create_task(asyncio.to_thread(state_save))
    else:
        await callback.answer()

    try:
        await callback.message.edit_text(settings_text(chat_id),
                                         reply_markup=settings_keyboard(chat_id))
    except TelegramBadRequest:
        pass
    except Exception:
        log.exception("مش قادر أحدّث رسالة الإعدادات")


@router.callback_query(F.data.startswith("m:"))
async def on_memory_cb(callback: CallbackQuery) -> None:
    action = (callback.data or "")[2:]
    chat_id = callback.message.chat.id if callback.message else callback.from_user.id

    if action == "close":
        await callback.answer()
        try:
            await callback.message.delete()
        except Exception:
            pass
        return
    if action == "all":
        history_clear(chat_id)
        memory_clear(chat_id)
        await callback.answer("مسحت كل حاجة ✅")
        asyncio.create_task(asyncio.to_thread(state_save))
    elif action.startswith("del:"):
        try:
            item_id = int(action[4:])
        except ValueError:
            await callback.answer()
            return
        removed = memory_delete(chat_id, item_id)
        await callback.answer("اتشالت ✅" if removed else "مش موجودة خلاص")
        asyncio.create_task(asyncio.to_thread(state_save))
    else:
        await callback.answer()

    try:
        await callback.message.edit_text(memory_text(chat_id),
                                         reply_markup=memory_keyboard(chat_id))
    except TelegramBadRequest:
        pass
    except Exception:
        log.exception("مش قادر أحدّث رسالة الذاكرة")


@router.message(Command("image"))
async def cmd_image(message: Message) -> None:
    await message.answer(MSG_PHOTO_INVITE)


@router.message(F.photo)
async def on_photo(message: Message) -> None:
    chat_id = message.chat.id
    caption = (message.caption or "").strip()
    if is_group(message) and not mentions_bot(message):
        return
    _, photo_used = get_usage(chat_id)
    if photo_used >= DAILY_IMAGE_LIMIT and not is_owner(message):
        await message.answer(MSG_CAP_IMAGE.format(limit=DAILY_IMAGE_LIMIT))
        return
    if not any_models_available():
        await message.answer(MSG_REST)
        return

    started = time.monotonic()
    await react(message, caption, is_photo=True)
    bump_usage(chat_id, "image", 1)
    stream = DraftStream(message)
    try:
        async with ChatActionSender(bot=message.bot, chat_id=chat_id,
                                    action=ChatAction.TYPING, interval=4.0):
            photo = message.photo[-1]
            if photo.file_size and photo.file_size > MAX_PHOTO_BYTES:
                bump_usage(chat_id, "image", -1)
                await message.answer(MSG_PHOTO_TOO_BIG)
                return
            document = await message.bot.get_file(photo.file_id)
            buffer = io.BytesIO()
            await message.bot.download_file(document.file_path, destination=buffer)
            raw = buffer.getvalue()
            if not raw or len(raw) > MAX_PHOTO_BYTES:
                bump_usage(chat_id, "image", -1)
                await message.answer(MSG_PHOTO_TOO_BIG)
                return
            data_url = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
            reply = await ask_photo(chat_id, caption, data_url, on_delta=stream)
    except ApiError as exc:
        bump_usage(chat_id, "image", -1)
        log.warning("فشل فهم الصورة: %s", (exc.detail or "")[:400])
        await message.answer(reply_failure_text(exc))
        return
    except Exception:
        bump_usage(chat_id, "image", -1)
        log.exception("خطأ غير متوقع في الصور")
        await message.answer(MSG_PHOTO_FAIL)
        return

    log.info("صورة: أول ظهور بعد %.1f ثانية، الرد كامل بعد %.1f ثانية.",
             (stream.first_at - started) if stream.first_at else -1,
             time.monotonic() - started)
    await send_long(message, reply)


@router.channel_post()
async def on_channel_post(message: Message) -> None:
    """البوت اتضاف أدمن في قناة: بيمسح الشتيمة، وبيرد لو حد ناداه."""
    chat_id = message.chat.id
    text = (message.text or message.caption or "").strip()
    if not text:
        return
    if has_profanity(text):
        await moderate(message.bot, chat_id, message)
        return
    if not mentions_bot(message):
        return
    text_used, _ = get_usage(chat_id)
    if text_used >= DAILY_TEXT_LIMIT:
        return
    if not any_models_available():
        return
    bump_usage(chat_id, "text", 1)
    clean = strip_mention(text) or text
    try:
        reply = await _run_models(build_messages(chat_id, clean))
    except ApiError as exc:
        reply = reply_failure_text(exc)
    await send_long(message, reply)


@router.message(F.sticker)
async def on_sticker(message: Message) -> None:
    """حد بعت ستيكر — نرد هزار خفيف، وأحيانًا بستيكر زيها."""
    chat_id = message.chat.id
    if is_group(message) and not mentions_bot(message):
        return
    emoji = getattr(message.sticker, "emoji", "") or ""
    # أسرع وأظرف رد: ستيكر زيها على طول، من غير أي كلام.
    sticker = pick_sticker(emoji)
    if sticker:
        try:
            await message.answer_sticker(sticker)
            return
        except Exception:
            log.warning("مش قادر أبعت الستيكر.", exc_info=True)
    text_used, _ = get_usage(chat_id)
    if text_used >= DAILY_TEXT_LIMIT and not is_owner(message):
        return
    if not any_models_available():
        return
    bump_usage(chat_id, "text", 1)
    try:
        reply = await _run_models(
            build_messages(chat_id, "بعتت ستيكر " + (emoji or "") + " — رد عليه رد هزار قصير، سطر واحد.")
        )
    except ApiError:
        reply = "😂"
    await send_long(message, reply)


@router.message(F.text, ~F.text.startswith("/"))
async def on_text(message: Message) -> None:
    chat_id = message.chat.id
    user_text = (message.text or "").strip()
    if not user_text:
        return

    # البوت لما بيرجع بعد غياب بيلاقي رسايل مستنية.
    # القديم خالص بيتساب، والجديد بيترد عليه عادي — عشان مفيش رسالة تضيع.
    try:
        sent_at = message.date
        if sent_at is not None:
            if sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=timezone.utc)
            age = (datetime.now(timezone.utc) - sent_at).total_seconds()
            if age > STALE_MESSAGE_SECONDS:
                log.info("رسالة قديمة (%.0f ثانية) — اتسابت.", age)
                return
            if age > 30:
                log.info("رسالة مستنية من %.0f ثانية — بترد عليها دلوقتي.", age)
    except Exception:
        log.debug("مش قادر أحسب عمر الرسالة.", exc_info=True)

    # طلب رسم: الرسم مش متاح على الخطة المجانية، بس الصور بنفهمها
    # في الجروبات: بنسكت غير لو حد نادانا، وبنمسح الشتيمة لو إحنا أدمن
    if is_group(message):
        if has_profanity(user_text):
            await moderate(message.bot, message.chat.id, message)
            return
        replied_message = getattr(message, "reply_to_message", None)
        if replied_message is not None and is_delete_request(user_text):
            # مسح بالطلب بس: أدمن بيطلب، أو حد بيبلّغ عن رسالة
            await moderate(message.bot, message.chat.id, replied_message)
            return
        if not mentions_bot(message):
            return
        user_text = strip_mention(user_text) or user_text

    if looks_like_image_request(user_text):
        await message.answer(MSG_PHOTO_INVITE)
        return

    text_used, _ = get_usage(chat_id)
    if text_used >= DAILY_TEXT_LIMIT and not is_owner(message):
        await message.answer(MSG_CAP_TEXT.format(limit=DAILY_TEXT_LIMIT))
        return
    if not any_models_available():
        await message.answer(MSG_REST)
        return

    started = time.monotonic()
    stream = DraftStream(message)
    bump_usage(chat_id, "text", 1)
    learned = False
    try:
        # التايبنج بيبدأ على طول قبل أي حاجة، وبيتكرر كل 4 ثواني لوحده
        async with ChatActionSender(bot=message.bot, chat_id=chat_id,
                                    action=ChatAction.TYPING, interval=4.0):
            if not is_group(message):
                await react(message, user_text)
                learned = handle_onboarding_reply(chat_id, user_text)
                fact = extract_fact(user_text)
                if fact:
                    memory_add(chat_id, fact)
            if is_fix_request(user_text) and is_group(message):
                user_text = ("صحّح الأخطاء الإملائية في النص ده ورجّعه مصحح بس، "
                             "من غير أي شرح:\n" + user_text)
            reply_context = ""
            replied = getattr(message, "reply_to_message", None)
            if replied is not None:
                reply_context = (replied.text or replied.caption or "").strip()
            streak, is_new_day = touch_streak(chat_id)

            search_block = ""
            if TAVILY_API_KEY and needs_search(user_text) and not search_used(chat_id):
                search_block = await web_search(user_text)
                if search_block:
                    bump_usage(chat_id, "search", 1)

            reply = await ask_text(chat_id, user_text, reply_context=reply_context,
                                   on_delta=stream, search_block=search_block)
    except ApiError as exc:
        bump_usage(chat_id, "text", -1)
        log.warning("فشل الرد: %s", (exc.detail or "")[:400])
        diag = ""
        if is_owner(message):
            diag = "\n\n[تشخيص] كود %s — %s" % (exc.status, (exc.detail or "")[:180])
            _names = [x["name"] for x in PROVIDERS]
            diag += "\n[مزودين] %s" % (" ".join(_names) if _names else "مفيش ولا واحد")
            _t = getattr(exc, "trace", "") or ""
            if _t:
                diag += "\n[اللي جربته] " + _t[:900]
        await message.answer(reply_failure_text(exc) + diag
                             + (await group_support_hint(message.bot, chat_id)
                                if is_group(message) else ""))
        return
    except Exception:
        bump_usage(chat_id, "text", -1)
        log.exception("خطأ غير متوقع في النص")
        await message.answer(pause_line()
                             + (await group_support_hint(message.bot, chat_id)
                                if is_group(message) else ""))
        return

    log.info("نص: أول ظهور بعد %.1f ثانية، الرد كامل بعد %.1f ثانية.",
             (stream.first_at - started) if stream.first_at else -1,
             time.monotonic() - started)

    final_text = reply + streak_suffix(streak, is_new_day)
    if is_group(message) and asks_for_help(user_text):
        final_text += await group_support_hint(message.bot, chat_id)
    if not learned and not is_group(message) and should_ask_onboarding(chat_id):
        final_text += "\n\n" + MSG_ONBOARD
        mark_onboarding_asked(chat_id)
    await send_long(message, final_text)


@router.message(F.voice)
async def on_voice(message: Message) -> None:
    chat_id = message.chat.id
    if is_group(message) and not mentions_bot(message):
        return
    voice = message.voice
    duration = int(getattr(voice, "duration", 0) or 0)
    size = int(getattr(voice, "file_size", 0) or 0)
    if duration > VOICE_MAX_SECONDS or size > VOICE_MAX_BYTES:
        await message.answer(MSG_VOICE_TOO_LONG)
        return
    text_used, _ = get_usage(chat_id)
    if text_used >= DAILY_TEXT_LIMIT and not is_owner(message):
        await message.answer(MSG_CAP_TEXT.format(limit=DAILY_TEXT_LIMIT))
        return
    if not any_models_available():
        await message.answer(MSG_REST)
        return

    bump_usage(chat_id, "text", 1)
    stream = DraftStream(message)
    try:
        async with ChatActionSender(bot=message.bot, chat_id=chat_id,
                                    action=ChatAction.TYPING, interval=4.0):
            document = await message.bot.get_file(voice.file_id)
            buffer = io.BytesIO()
            await message.bot.download_file(document.file_path, destination=buffer)
            audio_b64, audio_fmt = await prepare_voice(buffer.getvalue())
            if not audio_b64:
                bump_usage(chat_id, "text", -1)
                await message.answer(MSG_VOICE_FAIL)
                return
            reply = await ask_audio(chat_id, message.caption or "", audio_b64,
                                    audio_fmt=audio_fmt, on_delta=stream)
    except ApiError as exc:
        bump_usage(chat_id, "text", -1)
        log.warning("فشل رد الصوت: %s", (exc.detail or "")[:300])
        await message.answer(reply_failure_text(exc))
        return
    except Exception:
        bump_usage(chat_id, "text", -1)
        log.exception("خطأ غير متوقع في الصوت")
        await message.answer(MSG_VOICE_FAIL)
        return

    await send_long(message, reply)


async def chat_admin(bot_instance, chat_id: int, user_id: int) -> bool:
    """هل الشخص ده أدمن (أو صاحب) الشات ده؟"""
    if not user_id:
        return False
    try:
        member = await bot_instance.get_chat_member(chat_id=chat_id, user_id=user_id)
        return str(getattr(member, "status", "")) in ("administrator", "creator")
    except Exception:
        return False


@router.message(Command("setowner"))
async def cmd_setowner(message: Message) -> None:
    """أدمن الجروب بيحدد مين المسؤول اللي المشاكل تروح له."""
    chat_id = message.chat.id
    if not is_group(message):
        await message.answer("الأمر ده للجروبات بس.")
        return
    user_id = int(getattr(getattr(message, "from_user", None), "id", 0) or 0)
    if not await chat_admin(message.bot, chat_id, user_id):
        return                                  # مش أدمن: سكوت
    parts = (message.text or "").split(maxsplit=1)
    handle = (parts[1] if len(parts) > 1 else "").strip().lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9_]{3,32}", handle or ""):
        await message.answer("اكتبها كده: /setowner @username")
        return
    set_chat_owner(chat_id, handle, user_id)
    _owner_handle_cache[chat_id] = handle
    await message.answer("تمام، أي مشكلة هنا هتتحول لـ @" + handle + " 🙏")


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message) -> None:
    if WALLET_NUMBER:
        await message.answer(MSG_SUBSCRIBE.format(wallet=WALLET_NUMBER))
    else:
        await message.answer(MSG_SUBSCRIBE_NOWALLET)


@router.message(Command("resetquota"))
async def cmd_resetquota(message: Message) -> None:
    if not is_owner(message):
        return                       # مش صاحبه: سكوت
    reset_model_usage()
    await message.answer("تمام، صفّرت العدّاد ✅\nابعت أي رسالة دلوقتي وجرب.")


@router.message(Command("name"))
async def cmd_name(message: Message) -> None:
    chat_id = message.chat.id
    parts = (message.text or "").split(maxsplit=1)
    new_name = (parts[1] if len(parts) > 1 else "").strip()
    if not new_name:
        current = get_settings(chat_id)["name"] or "مش عارف"
        await message.answer("اسمك عندي: " + current + "\nلو عايز تغيّره اكتب: /name صدام")
        return
    new_name = new_name[:40]
    set_setting(chat_id, name=new_name, onboarded=1)
    await message.answer("تمام، من دلوقتي اسمك " + new_name + " ✅")


@router.message(Command("myid"))
async def cmd_myid(message: Message) -> None:
    await message.answer(MSG_MYID.format(chat_id=message.chat.id))


# --- أوامر صاحب البوت بس (OWNER_ID) ----------------------------------------
@router.message(Command("subs"))
async def cmd_subs(message: Message) -> None:
    if not is_owner(message):
        return                       # مش صاحبه: سكوت خالص
    stats = admin_stats()
    await message.answer(
        "أرقام البوت دلوقتي:\n"
        f"• الناس اللي كلّمتني: {stats['total']}\n"
        f"• مشتركين: {stats['subs']}\n"
        f"• قافلين البوت: {stats['blocked']}\n"
        f"• ساكتين من أسبوع: {stats['quiet']}"
    )


@router.message(Command("find"))
async def cmd_find(message: Message) -> None:
    if not is_owner(message):
        return
    query = ((message.text or "").split(maxsplit=1) + [""])[1].strip()
    rows = admin_find(query)
    if not rows:
        await message.answer("مفيش حد بالاسم أو الرقم ده.")
        return
    lines = []
    for row in rows[:10]:
        name = row["name"] or "من غير اسم"
        until = row["sub_until"] or "مش مشترك"
        blocked = "قافل" if row["blocked"] else "شغال"
        lines.append(f"{row['chat_id']} — {name} — {until} — {blocked} "
                     f"— آخر مرة: {row['last_seen_day'] or 'مش معروف'}")
    await message.answer("\n".join(lines))


@router.message(Command("grant"))
async def cmd_grant(message: Message) -> None:
    if not is_owner(message):
        return
    parts = (message.text or "").split()
    if len(parts) < 3:
        await message.answer("اكتبها كده: /grant 123456789 30")
        return
    try:
        target, days = int(parts[1]), int(parts[2])
    except ValueError:
        await message.answer("الرقم أو عدد الأيام مش صح.")
        return
    until = admin_grant(target, days)
    await message.answer(f"تمام، {target} مشترك لحد {until}.")


@router.message(Command("revoke"))
async def cmd_revoke(message: Message) -> None:
    if not is_owner(message):
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("اكتبها كده: /revoke 123456789")
        return
    try:
        target = int(parts[1])
    except ValueError:
        await message.answer("الرقم مش صح.")
        return
    admin_revoke(target)
    await message.answer(f"تمام، اشتراك {target} اتقفل.")


@router.message()
async def on_other(message: Message) -> None:
    if is_group(message):
        return                       # في الجروبات مش بنتدخل من نفسنا
    await message.answer(
        "أنا بفهم الكلام المكتوب والصور والرسايل الصوتية 🙏\n"
        "اكتبلي، أو ابعت صورة أو فويس، وأنا هرد عليك."
    )


# ----------------------------------------------------------------------------
#  رسالة الصبح (اختيارية) — بتتبعت أول ما العملية تقوم لو الساعة عدّت
# ----------------------------------------------------------------------------
def due_checkins() -> list:
    """المستخدمين اللي طلبوا رسالة صبح ولسه مجاتلهمش النهارده."""
    rows = []
    with _db_lock:
        conn = db_connect()
        try:
            rows = conn.execute(
                "SELECT chat_id, tz, checkin_hour, last_checkin_day FROM settings WHERE checkin = 1"
            ).fetchall()
        finally:
            conn.close()
    ready = []
    for row in rows:
        try:
            tz = ZoneInfo(row["tz"] or DEFAULT_TZ)
        except Exception:
            tz = CAIRO_TZ
        now = datetime.now(tz)
        today = now.strftime("%Y-%m-%d")
        if row["last_checkin_day"] == today:
            continue
        if now.hour < int(row["checkin_hour"] if row["checkin_hour"] is not None else 10):
            continue
        ready.append((int(row["chat_id"]), today))
    return ready


async def flush_checkins(bot: Bot) -> None:
    """بيبعتها مرة واحدة في اليوم لكل واحد، ومن غير ما نوعد بوقت بالظبط."""
    for chat_id, today in due_checkins():
        try:
            await bot.send_message(chat_id, MSG_CHECKIN)
        except Exception as exc:
            log.info("رسالة الصبح مش راضية تتبعت لـ %s: %s", chat_id, exc)
        set_setting(chat_id, last_checkin_day=today)


async def checkin_loop(bot: Bot) -> None:
    while True:
        await asyncio.sleep(600)
        try:
            await flush_checkins(bot)
        except Exception:
            log.exception("خطأ في رسايل الصبح (البوت مكمّل عادي).")


async def set_bot_commands(bot: Bot) -> None:
    """قايمة الأوامر اللي بتظهر جنب خانة الكتابة.

    فيه قايمة للكل، وقايمة زيادة بتظهر لصاحب البوت بس.
    """
    commands = [
        BotCommand(command="start", description="نبدأ من الأول"),
        BotCommand(command="help", description="الأوامر والمساعدة"),
        BotCommand(command="usage", description="استخدامك النهارده"),
        BotCommand(command="settings", description="التوقيت وطول الرد"),
        BotCommand(command="memory", description="اللي البوت فاكره عنك"),
        BotCommand(command="forget", description="امسح الكلام اللي فات"),
        BotCommand(command="subscribe", description="الاشتراك والدعم"),
        BotCommand(command="support", description="كلم اللي ورا البوت"),
        BotCommand(command="myid", description="رقمك عندي"),
        BotCommand(command="name", description="غيّر اسمك عندي"),
    ]
    owner_only = [
        BotCommand(command="subs", description="أرقام البوت"),
        BotCommand(command="grant", description="اشتراك لحد"),
        BotCommand(command="revoke", description="تشيل اشتراك"),
        BotCommand(command="find", description="تدور على حد"),
        BotCommand(command="resetquota", description="صفّر عدّاد الموديلات"),
    ]
    try:
        await bot.set_my_commands(commands)
    except Exception as exc:
        log.info("مش قادر أظبط قايمة الأوامر: %s", exc)

    # القايمة الزيادة دي بتظهر لصاحب البوت لوحده
    if OWNER_ID:
        try:
            await bot.set_my_commands(
                commands + owner_only,
                scope=BotCommandScopeChat(chat_id=int(OWNER_ID)),
            )
        except Exception as exc:
            log.info("مش قادر أظبط قايمة أوامر صاحب البوت: %s", exc)


# ----------------------------------------------------------------------------
#  سيرفر صحي بسيط (Health server) — Render محتاج البورت مفتوح
# ----------------------------------------------------------------------------
class HealthHandler(BaseHTTPRequestHandler):
    """أي طلب بيرد 200 — ده اللي بيخلي Render يقول إن الخدمة شغالة."""

    def _reply(self, with_body: bool) -> None:
        body = "صديق الشدة شغال ✅".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if with_body:
            self.wfile.write(body)

    def do_GET(self) -> None:      # noqa: N802
        self._reply(True)

    def do_HEAD(self) -> None:     # noqa: N802
        self._reply(False)

    def log_message(self, fmt, *args) -> None:
        """بنخلي سجلات Render نضيفة من طلبات الـ pinger."""
        return


def start_health_server(port: int) -> None:
    """بيفتح السيرفر في ثريد منفصل، والبوت بيكمّل شغله عادي."""
    try:
        httpd = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    except OSError as exc:
        log.warning("مش قادر أفتح البورت %s: %s — البوت هيكمّل من غيره.", port, exc)
        return
    thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="health")
    thread.start()
    log.info("سيرفر الصحة شغال على البورت %s ✅", port)


def build_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher


def check_env() -> list:
    problems = []
    if not BOT_TOKEN:
        problems.append("BOT_TOKEN مش موجود.")
    elif ":" not in BOT_TOKEN:
        problems.append("BOT_TOKEN شكله مش مظبوط (لازم يكون فيه نقطتين رفع : ).")
    if not PROVIDERS:
        problems.append("مفيش أي مفتاح شغّال (GEMINI_API_KEY أو GROQ_API_KEY).")
    return problems


def print_setup_help(problems: list) -> None:
    print("\n" + "=" * 62)
    print("  البوت مش هيقدر يقوم — فيه حاجة ناقصة في الإعدادات")
    print("=" * 62)
    for item in problems:
        print("  • " + item)
    print("")
    print("  الحل من الموبايل على Render:")
    print("  1) افتح dashboard.render.com واختار الخدمة بتاعتك.")
    print("  2) من القايمة اللي على الشمال دوس Environment.")
    print("  3) دوس Add variable وضيف الاتنين دول:")
    print("       BOT_TOKEN      = التوكن اللي أخدته من BotFather")
    print("       GEMINI_API_KEY = المفتاح من Google AI Studio")
    print("  4) من زرار الحفظ اختار Save and deploy، واستنى الـ deploy يخلص.")
    print("")
    print("  ⚠️  متحطش التوكن ولا المفتاح في الكود نفسه — Secrets بس.")
    print("=" * 62 + "\n")


async def main() -> None:
    problems = check_env()
    if problems:
        print_setup_help(problems)
        sys.exit(1)

    db_init()
    log.info("قاعدة البيانات جاهزة: %s", DB_PATH)
    state_load()
    install_signal_handlers()
    start_health_server(PORT)
    log.info("المزودين: %s", " | ".join(
        "%s(%s موديل، %s مفتاح، %s/يوم)" % (p["name"], len(p["models"]),
                                            len(p["keys"]), p["limit"])
        for p in PROVIDERS) or "مفيش")

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=None))
    dispatcher = build_dispatcher()

    try:
        me = await bot.get_me()
        global BOT_USERNAME
        BOT_USERNAME = str(getattr(me, "username", "") or "")
        log.info("تمام ✅ متصل بتليجرام باسم @%s", me.username)
    except TelegramUnauthorizedError:
        print("\n" + "=" * 62)
        print("  التوكن غلط ❌")
        print("=" * 62)
        print("  تليجرام رفض BOT_TOKEN.")
        print("  افتح BotFather على تليجرام، اختار بوتك، واعمل:")
        print("     API Token  ->  copy")
        print("  وبعدين حطه في Environment على Render باسم BOT_TOKEN بالظبط،")
        print("  واختار Save and deploy.")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)
    except TelegramNetworkError as exc:
        print("\n" + "=" * 62)
        print("  مش قادر أوصل لتليجرام 📡")
        print("=" * 62)
        print(f"  {exc}")
        print("  اتأكد إن الخدمة شغالة على Render، وجرب Manual Deploy تاني.")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)
    except Exception as exc:
        print("\n" + "=" * 62)
        print("  حصلت مشكلة وأنا ببدأ ❌")
        print("=" * 62)
        print(f"  {exc}")
        print("=" * 62 + "\n")
        await bot.session.close()
        sys.exit(1)

    await set_bot_commands(bot)
    try:
        await load_stickers(bot)
    except Exception:
        log.warning("تحميل الستيكرز فشل — البوت هيكمّل من غيرها.", exc_info=True)
    print("\n  البوت شغال ✅  —  سيب الخدمة شغالة على Render.\n")

    state_task = asyncio.create_task(state_loop())
    checkin_task = asyncio.create_task(checkin_loop(bot))
    try:
        await flush_checkins(bot)          # اللي ساعته عدّت وهو نايم
    except Exception:
        log.exception("رسايل الصبح وقت البدء فشلت (مكمّلين عادي).")
    # البولينج بيعيد نفسه لو حصل أي قطع — البوت مبيقعش تاني.
    # drop_pending_updates=False معناها إن اللي اتبعت والبوت واقف بيتقرا بدل ما يترمي.
    try:
        attempt = 0
        while True:
            try:
                attempt += 1
                await dispatcher.start_polling(
                    bot,
                    drop_pending_updates=False,
                    handle_signals=False,
                    close_bot_session=False,
                )
                break
            except asyncio.CancelledError:
                raise
            except Exception:
                wait = min(3 * attempt, 20)
                log.exception("الاتصال بتليجرام اتقطع — إعادة المحاولة بعد %s ثانية.", wait)
                await asyncio.sleep(wait)
    finally:
        state_task.cancel()
        checkin_task.cancel()
        await bot.session.close()
        for _client in list(_clients.values()):
            if not _client.is_closed:
                await _client.aclose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n  البوت وقف. اعمل Manual Deploy من Render لما تحب تشغله.\n")

# API Reference (Generated from Contracts)

Generated from `docs/openapi.yaml`, `docs/participant-ws.yaml`, `docs/host-ws.yaml`, `docs/railway-openapi.yaml`, `docs/railway-ws.yaml`, `docs/addons-ws.yaml`.

## Table of Contents
- [Session](#feature-session)
- [Identity](#feature-identity)
- [Participant State](#feature-participant-state)
- [Host State](#feature-host-state)
- [Slides](#feature-slides)
- [Activity](#feature-activity)
- [Poll](#feature-poll)
- [Word Cloud](#feature-word-cloud)
- [Q&A](#feature-qa)
- [Code Review](#feature-code-review)
- [Debate](#feature-debate)
- [Scores & Leaderboard](#feature-scores--leaderboard)
- [Emoji Reactions](#feature-emoji-reactions)
- [Paste & File Upload](#feature-paste--file-upload)
- [Notes, Summary & Agenda](#feature-notes,-summary--agenda)
- [Feedback](#feature-feedback)
- [Bug Reports](#feature-bug-reports)
- [Cross-cutting: Reload](#feature-cross-cutting-reload)
- [Infrastructure](#feature-infrastructure)
- [Misc](#feature-misc)
- [Aishare](#feature-aishare)
- [Attendees](#feature-attendees)
- [Attention](#feature-attention)
- [Files](#feature-files)
- [Fx](#feature-fx)
- [Host-Machine](#feature-host-machine)
- [Intellij](#feature-intellij)
- [Materials Zip](#feature-materials-zip)
- [Paste](#feature-paste)
- [Prompts](#feature-prompts)
- [Quiz](#feature-quiz)
- [Wiki](#feature-wiki)

## Feature: Session

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Daemon Status<br>`GET /api/daemon-status` | - | `code_timestamp?: string` |
| Get Log Level<br>`GET /api/log-level` | - | `level: 'info' \| 'debug'` |
| Set Log Level<br>`POST /api/log-level` | `level: 'info' \| 'debug'` | - |
| Get Session Active, public endpoint: returns the active session_id or null.<br>`GET /api/session/active` | - | `session_id?: string` |
| Host starts a new session (creates folder, assigns session_id, clean slate). For fresh sessions the local folder is created immediately so DriveFS can sync it up to Google Drive; we then poll DriveFS for the resulting URL up to 15s before returning. The host UI only navigates into the session once we respond, so this guarantees a usable gdrive_url is in place.<br>`POST /api/session/create` | `name: string`<br>`type: 'workshop' \| 'talk'` | `session_name: string`<br>`session_id: string`<br>`join_url: string` |
| Host ends the current session. Railway closes WS connections on session end.<br>`POST /api/session/end` | - | - |
| List Session Folders<br>`GET /api/session/folders` | - | `folders: list[FolderInfo{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`name:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`session_type?:string`<br>`}]` |
| Host resumes an existing session folder. Like /create, this requires Google Drive to be running so we can resolve the folder's GDrive URL for the participant view. Returns 503 if unavailable.<br>`POST /api/session/resume` | `folder: string` | `session_name: string`<br>`session_id: string`<br>`join_url: string` |
| Talk Presentation Path, host drops a PPTX file during a talk — resolve GDrive URL, trigger Railway download, push current_slide_updated.<br>`POST /api/session/talk-presentation-path` | `path: string` | - |

### Railway WS
| Message | Payload |
| --- | --- |
| Daemon announces current active session to Railway on connect or session change<br>`set_session_id` | `session_id?: string` |

### Addons WS
| Message | Payload |
| --- | --- |
| Notify addons that a workshop session has started<br>`session_started` | `participant_url: string  # Full URL for participants to join the session` |
| Notify addons that the workshop session has ended<br>`session_ended` | - |

## Feature: Identity

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Report Activity, merge a participant's per-view engagement deltas (active seconds/visits/clicks); called by the participant page at most every ~30s while active, and on tab-hide/unload; idle/backgrounded tabs send nothing.<br>`POST /api/participant/activity` | `current_view?: string`<br>`deltas?: dict[str, ViewEngagementDelta{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`seconds?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`visits?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`clicks?:int`<br>`}]` | - |
| Set Location, store participant city/timezone.<br>`PUT /api/participant/location` | `location: string` | - |
| Rename Participant, returns 400 if not yet registered; A duplicate name is accepted (never a 409): the response carries a soft `name_conflict` flag and the participant stays admitted.<br>`PUT /api/participant/name` | `name: string` | `name_conflict?: bool` |
| Register Participant, idempotent for returning participants.<br>`POST /api/participant/register` | `name?: string`<br>`location?: string` | `name: string`<br>`name_conflict?: bool` |
| Rejoin Participant, lookup-only identity restore for returning UUIDs in current session.<br>`POST /api/participant/rejoin` | - | `name: string`<br>`name_conflict?: bool` |

### Participant WS
| Message | Payload |
| --- | --- |
| Participant total count changed<br>'count' includes all known non-host participants in the active session.<br>`active_participants_count_updated` | `count: int` |
| Roster display names changed (join / rename / leave)<br>SECURITY: display names only — never UUIDs or any stable per-user id (a leaked UUID enables impersonation via X-Participant-ID).<br>In-session duplicate detection is UUID-free: count occurrences of your own name in 'names' (>=2 => duplicate).<br>`participant_names_updated` | `names: list[string]` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Resolve Participant Locations, backfill city name + timezone + country for all participants missing geo metadata.<br>`POST /api/{session_id}/host/participants/resolve-locations` | - | - |
| Delete Participant, purges roster entry, score, quiz/poll votes, own Q&A questions and debate arguments, upvotes, pastes and uploads (daemon/participant/purge.py); loopback-only: 403 for any request carrying the Railway proxy marker; 404 for an unknown id; 409 while the participant is still active (connected, or heard from in the last 90s) — pass ?force=true to delete anyway; participant_id comes from GET /api/{session_id}/host/state → participants[].uuid.<br>`DELETE /api/{session_id}/host/participants/{participant_id}` | - | `participant_id: string`<br>`name: string`<br>`removed?: dict[str, int]`<br>`was_active?: bool` |

### Host WS
| Message | Payload |
| --- | --- |
| Participant list changed (join/register/rename/location) — sent by daemon directly<br>`participant_list_updated` | `participants: list[HostParticipant{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`uuid:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`name:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`score:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`location?:string`<br>`}]` |

### Railway WS
| Message | Payload |
| --- | --- |
| Participant connected or disconnected from Railway<br>`participant_presence` | `uuid: string  # Participant UUID`<br>`online: bool`<br>`tz?: string  # Browser-reported IANA timezone (only sent on online=true)` |
| Railway pushes current online participant list to newly connected daemon<br>`daemon_state_push` | `online_participants: list[string]  # UUIDs of currently online participants` |

## Feature: Participant State

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Participant State, return full personalised state for a participant — used on page load and WS reconnect; returns participant-personalized full state snapshot.<br>`GET /api/participant/state` | - | `mode: string`<br>`my_score: int`<br>`my_score_token: string`<br>`my_name: string`<br>`current_activity: string`<br>`session_name?: string`<br>`participant_names?: list[string]`<br>`wordcloud: WordcloudData{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`words:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`word_order:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`topic:string`<br>`}`<br>`qa_questions: list[QAQuestionParticipant{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvote_count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`answered:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`timestamp:number`<br>&nbsp;&nbsp;&nbsp;&nbsp;`is_own:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`has_upvoted:bool`<br>`}]`<br>`quiz?: QuizData{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`multi:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`correct_count?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`end_timer_seconds?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`end_timer_started_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`correct_indices?:list[int]`<br>`}`<br>`quiz_active: bool`<br>`my_voted_indices?: list[int]`<br>`quiz_correct_indices?: list[int]`<br>`poll?: dict[str, any]`<br>`poll_active?: bool`<br>`my_poll_voted_indices?: list[int]`<br>`poll_vote_counts?: list[int]`<br>`aishare: AiShareParticipantState{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`active:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`revealed:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`questions:list[AiShareQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`kind:'slider' \| 'choice' \| 'multi' \| 'ranking'`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`options?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`host_options?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`host_option_of?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`other_option?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`other_presets?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`group?:AiShareOptionGroup{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`label:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`options:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`parent?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`order?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`option_links?:list[AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`hint?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`low?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`high?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`reversed?:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`future?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`future_link?:AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`links?:list[AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`tips?:dict[str, list[string]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`results:list[AiShareResult{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`count?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`values?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`spans?:list[list[int]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`counts?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`hearts?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`others?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`other_values?:list[AiShareOtherValue{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`count?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`items?:list[AiShareRankedItem{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`score?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`custom?:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_answers?:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_others?:dict[str, list[string]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_hearts?:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_votes?:dict[str, dict[str, int]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_spreads?:dict[str, int]`<br>`}`<br>`codereview: CodeReviewParticipantState{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`snippet?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`language?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`phase?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`confirmed_lines?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_selections?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`line_percentages?:dict[str, int]`<br>`}`<br>`debate: DebateData{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`statement?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`phase?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_side?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_is_champion:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`my_auto_assigned?:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`side_counts:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`arguments:list[DebateArgumentParticipant{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`side:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`upvote_count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`ai_generated:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`merged_into?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`is_own:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`has_upvoted:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`champions:dict[str, bool]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`first_side?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`round_index?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`round_timer_seconds?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`round_timer_started_at?:string`<br>`}`<br>`slides_current?: CurrentSlide{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`slug:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`page:int`<br>`}`<br>`talk_presentation_slug?: string`<br>`notes_updated_at?: string`<br>`summary_updated_at?: string`<br>`wiki_updated_at?: string`<br>`summary_scroll?: SummaryScrollPosition{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`block_key:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`path?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`within?:number`<br>&nbsp;&nbsp;&nbsp;&nbsp;`summary_updated_at?:string`<br>`}`<br>`wiki_note?: string`<br>`wiki_takeaways?: list[string]`<br>`wiki_days?: list[int]`<br>`wiki_grey_past?: bool`<br>`wiki_stars?: dict[str, int]`<br>`wiki_my_stars?: list[string]`<br>`wiki_starrers?: int`<br>`wiki_stars_revealed?: bool`<br>`wiki_done?: bool`<br>`talk_notes?: TalkNotesMsg{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`line?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`selection?:TalkNotesSelection{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`start_line:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`start_char:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`end_line:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`end_char:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>&nbsp;&nbsp;&nbsp;&nbsp;`collapsed?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`type?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`revision?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text?:string`<br>`}`<br>`presenter_view?: string`<br>`slides_seen?: SeenDeckState{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`slug:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`updated_at?:string`<br>`}`<br>`files_count?: int`<br>`prompts_count?: int`<br>`gdrive_url?: string`<br>`feedback_url?: string`<br>`has_agenda?: bool`<br>`emoji_catalog: list[EmojiDef{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`emoji:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`title:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`section:'primary' \| 'stacked' \| 'signal'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`stack_of?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`badge?:string`<br>`}]`<br>`abcd_poll?: AbcdPollUpdatedMsg{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`type?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`counts:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`voters:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`resets_in_s:int`<br>`}`<br>`my_abcd?: list[string]`<br>`attention_enabled?: bool` |

## Feature: Host State

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Host State, return full state for host page load — replicates Railway build_for_host(); returns host-facing full state snapshot.<br>`GET /api/{session_id}/host/state` | - | `type?: string`<br>`mode: string`<br>`current_activity: string`<br>`participant_count: int`<br>`participants: list[HostParticipant{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`uuid:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`name:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`score:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`location:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`location_tz?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`location_country?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`paste_texts?:list[PasteEntry{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`received_files?:list[UploadedFileEntry{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`filename:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`size:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`disk_path:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`seen_by_host:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`engagement?:dict[str, dict[str, any]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`last_active_at?:number`<br>&nbsp;&nbsp;&nbsp;&nbsp;`last_view?:string`<br>`}]`<br>`emoji_global_enabled?: bool`<br>`attention_enabled?: bool`<br>`daemon_connected: bool`<br>`railway_connected: bool`<br>`overlay_connected: bool`<br>`gdrive_running: bool`<br>`wordcloud_words: dict[str, int]`<br>`wordcloud_word_order: list[string]`<br>`wordcloud_topic: string`<br>`qa_questions: list[HostQAQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`author:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`author_uuid:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvote_count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvoters:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`answered:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`timestamp:number`<br>`}]`<br>`codereview: HostCodeReviewState{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`snippet?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`language?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`phase?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`confirmed_lines?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`selections?:dict[str, list[int]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`line_percentages?:dict[str, int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`line_counts?:dict[str, int]`<br>`}`<br>`debate_statement?: string`<br>`debate_phase?: string`<br>`debate_side_counts: dict[str, int]`<br>`debate_sides: dict[str, string]`<br>`debate_arguments: list[DebateArgumentHost{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`author_uuid:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`side:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvoters:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`ai_generated:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`merged_into?:string`<br>`}]`<br>`debate_champions: dict[str, string]`<br>`debate_auto_assigned: list[string]`<br>`debate_first_side?: string`<br>`debate_round_index?: int`<br>`debate_round_timer_seconds?: int`<br>`debate_round_timer_started_at?: string`<br>`talk_presentation_name?: string`<br>`talk_presentation_slug?: string`<br>`slides_log_deep_count: int`<br>`slides_log_topic?: string`<br>`session_id?: string`<br>`join_base_url: string`<br>`daemon_session_folder?: string`<br>`daemon_session_notes?: string`<br>`session_type?: string`<br>`notes_updated_at?: string`<br>`summary_updated_at?: string`<br>`transcript_line_count: int`<br>`transcript_total_lines: int`<br>`transcript_latest_ts?: string` |

## Feature: Slides

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Slides Decks, returns cache status snapshot for all known decks on initial page load; decks_updated WS carries full data so no re-polling needed.<br>`GET /api/participant/slides/decks` | - | `decks?: dict[str, Deck{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`status:SlideCacheStatus: 'not_cached' \| 'cached' \| 'downloading' \| 'download_failed'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`size_bytes?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`downloaded_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`modified_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`title:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`error?:string`<br>`}]` |

### Participant WS
| Message | Payload |
| --- | --- |
| Host navigated to a new slide<br>`current_slide_updated` | `current_slide: CurrentSlide{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`slug:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`page:int`<br>`}` |
| Host cleared the shown slides — drop every slide on screen and wait for the next one<br>`slides_cleared` | - |
| Deck cache status changed — contains full cache map to avoid polling<br>Compare incoming decks[slug].downloaded_at against previous value to detect content changes (re-download).<br>`decks_updated` | `decks?: dict[str, Deck{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`status:'not_cached' \| 'cached' \| 'downloading' \| 'download_failed'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`size_bytes?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`downloaded_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`modified_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`title:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`error?:string`<br>`}]` |
| The session's "Seen slides" deck changed (a slide shown, or a new version of one)<br>`slides_seen_updated` | `slug: string  # The deck's slug; the PDF is at /{session_id}/api/slides/download/{slug}`<br>`count: int  # Pages in the deck`<br>`updated_at?: string  # The deck's version (ISO 8601), the participant's cache key` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Slides Compilation, compile all viewed slide pages into one PDF and return as a download; long-running: may trigger Railway to download PDFs from Google Drive first; progress is logged to the daemon log.<br>`GET /api/{session_id}/host/slides-compilation` | - | `any` |
| Clear Shown Slides, host wipes the shown slides so the audience starts clean; resets the current slide and the slide history; connected phones drop every slide on screen, and one joining afterwards waits for the next slide.<br>`POST /api/{session_id}/host/slides/clear` | - | `ok?: bool` |
| Clear Seen Slides, empty the session's "Seen slides" deck only, leaving the rest of the shown-slides state alone; loopback only.<br>`DELETE /api/{session_id}/host/slides/seen` | - | `ok?: bool` |
| Report Slide Seen, loopback only.<br>`POST /api/{session_id}/host/slides/seen` | `path: string`<br>`slide_id: int`<br>`slide?: int`<br>`deck?: string` | `ok?: bool` |

### Host WS
| Message | Payload |
| --- | --- |
| Deck cache status changed — contains full cache map to avoid polling<br>Compare incoming decks[slug].downloaded_at against previous value to detect content changes (re-download).<br>`decks_updated` | `decks?: dict[str, Deck{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`status:'not_cached' \| 'cached' \| 'downloading' \| 'download_failed'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`size_bytes?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`downloaded_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`modified_at?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`title:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`error?:string`<br>`}]` |
| PDF was successfully downloaded to Railway and is ready to serve<br>`talk_pdf_ready` | `slug: string` |
| PDF download from Google Drive failed — host should be notified<br>`talk_pdf_failed` | - |

### Railway REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Store the whole deck as PowerPoint prints it, the daemon prints the deck in PowerPoint on the trainer's Mac and sends the PDF (daemon/slides/local_publish.py); replaces whatever is cached for the slug, Google Drive's conversion included; the daemon receives a slide_log "download_slide_completed" over WS and broadcasts decks_updated to participants.<br>`POST /api/slides/deck/{slug}` | `file: string` | `Deck cached; its SHA256 and size` |
| Replace the pages of the cached deck that a save changed, only the changed slides, printed by PowerPoint, put into the cached deck at `positions`; refused with 409 unless the cached deck is the one the daemon expects (`base_sha256`): after a restart, or with Google Drive's version in the cache, the daemon then sends the whole deck to /api/slides/deck/{slug}.<br>`POST /api/slides/pages/{slug}` | `base_sha256: string  # SHA256 of the deck these pages belong to.`<br>`positions: string  # JSON list of the 1-based pages to replace, in the order of the pages sent.`<br>`file: string` | `Pages replaced; the new deck's SHA256 and size` |
| Refresh slide PDF cache from Google Drive, unified entry point for both the participant cache-miss path and the daemon's PPTX-watcher path; marks the slug stale, deletes the old cached PDF, downloads from Drive, and returns the new SHA256; per-slug deduplication: parallel calls for the same slug share one in-flight fetch; the daemon receives a slide_log "completed" event over WS and broadcasts decks_updated to participants.<br>`POST /api/slides/refresh/{slug}` | `drive_export_url: string  # Google Drive PDF export URL for the slide deck.` | `status: string  # Always "cached" on success.`<br>`sha256: string  # SHA-256 hex digest of the cached PDF file.`<br>`size: int  # File size in bytes.` |
| Upload a slide PDF directly to Railway, multipart upload (file + optional slug + optional name) used by the host UI to add a slide deck without going through Google Drive; stored in the runtime "uploaded slides" directory and broadcast via decks_updated.<br>`POST /api/slides/upload` | `file: string  # PDF file to upload.`<br>`slug?: string  # Optional slug; derived from filename when omitted.`<br>`name?: string  # Optional display name; derived from filename when omitted.` | `ok: bool`<br>`slide: dict  # Resulting slide entry (slug, name, url, updated_at, source).` |

### Railway WS
| Message | Payload |
| --- | --- |
| Railway requests daemon to sync static files and PDF cache<br>`sync_files` | `static_hashes: dict[str, string]  # filename → hash of current Railway-served static file`<br>`pdf_slugs: dict[str, string]  # slug → drive_export_url for known PDF slides` |

### Addons WS
| Message | Payload |
| --- | --- |
| Current PowerPoint slide changed<br>`slide_presenting_now` | `deck: string  # PowerPoint file name`<br>`slide: int  # 1-based slide number`<br>`presenting: bool  # Whether slideshow mode is active` |
| Periodic delta of per-slide viewing durations (sent every 60s)<br>`slides_viewed` | `slides: list[SlideViewDelta{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`fileName:string  # PowerPoint file name`<br>&nbsp;&nbsp;&nbsp;&nbsp;`page:int  # 1-based slide number`<br>&nbsp;&nbsp;&nbsp;&nbsp;`seconds:int  # Seconds viewed since last report (delta)`<br>`}]  # Delta viewing durations since last send` |

## Feature: Activity

### Participant WS
| Message | Payload |
| --- | --- |
| `activity_updated` | `current_activity: 'none' \| 'quiz' \| 'wordcloud' \| 'qa' \| 'codereview' \| 'debate'` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host sets the current activity.<br>`POST /api/{session_id}/host/activity` | `activity: string` | `ok?: bool`<br>`current_activity: string` |
| Host sets the current activity.<br>`PUT /api/{session_id}/host/activity` | `activity: string` | `ok?: bool`<br>`current_activity: string` |

## Feature: Poll

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Cast Poll Vote, participant casts/changes their vote; empty list clears the vote.<br>`POST /api/participant/poll/vote` | `options: list[int]` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Poll started by host — participant should reset per-session vote tracking<br>Bare signal; WS ordering guarantees poll_updated arrives immediately after.<br>Participant should clear any previously stored vote selection on receiving this.<br>`poll_opened` | - |
| Poll snapshot — fires on start, host edits, stop, and votes when public=true<br>`counts` is present when `poll.public` is true OR when the poll has been ended (read-only results until Clear); absent → hide per-option bars.<br>`counts[i]` is the number of votes for `poll.options[i]`.<br>`ended=true` flips the participant UI to a read-only results view that lingers until host clicks Clear.<br>`poll_updated` | `poll: Poll{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`multi:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`public:bool  # When true, counts are broadcast to participants`<br>`}`<br>`counts?: list[int]  # Per-option vote counts; present when poll.public OR poll has been ended`<br>`ended?: bool  # True after host clicked Stop, until Clear is clicked. Participant view becomes read-only.` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Poll, host snapshot fetch on tab activation; subsequent updates via WS.<br>`GET /api/{session_id}/host/poll` | - | `any` |
| Clear Poll, full reset: drop draft, votes, and host extras; broadcasts activity off and pushes an empty host snapshot so all host tabs sync.<br>`POST /api/{session_id}/host/poll/clear` | - | - |
| Start Poll, validate the draft, set started, broadcast open signals.<br>`POST /api/{session_id}/host/poll/start` | - | - |
| Stop Poll, end the live poll but keep the draft, votes and host_extras so participants and host both see the final results read-only until Clear; current_activity stays "poll" so participants do not get routed away from the view.<br>`POST /api/{session_id}/host/poll/stop` | - | - |
| Update Poll, host pushes latest draft; validates option deletion + multi flip while running, wipes votes on multi flip, broadcasts updates.<br>`PUT /api/{session_id}/host/poll/update` | `question: string`<br>`options: list[string]`<br>`multi: bool`<br>`public: bool` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Host-only poll snapshot — always carries full counts regardless of public flag<br>Sent exclusively to the host channel (notify_host). Participants never receive this.<br>`counts[i]` is the number of votes for `poll.options[i]` (participant_counts[i] + host_extras[i]).<br>`poll` is null when the host cleared the draft; `started` reflects whether a poll is currently live.<br>`ended=true` after host clicked Stop, until Clear; counts + draft preserved, edits locked.<br>`poll_host_update` | `poll?: Poll{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`multi:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`public:bool  # When true, counts are broadcast to participants`<br>`}`<br>`started?: bool  # True while a poll is live; false after Stop or Clear`<br>`ended?: bool  # True after host clicked Stop, until Clear. Host UI locks edits and keeps showing results.`<br>`counts?: list[int]  # Per-option total vote counts (participant + host extras)`<br>`voted_count?: int  # Total number of distinct participants who have voted`<br>`participant_counts?: list[int]  # Per-option vote counts from real participants only`<br>`host_extras?: list[int]  # Per-option host-added extras (e.g. for chat answers); total = participant + extras` |

## Feature: Word Cloud

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant submits a word to the word cloud.<br>`POST /api/participant/wordcloud/word` | `word: string` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Word cloud state changed (new word or topic update)<br>`wordcloud_updated` | `words: dict[str, int]  # word → count`<br>`word_order: list[string]  # Newest-first insertion order`<br>`topic: string` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host clears the word cloud.<br>`POST /api/{session_id}/host/wordcloud/clear` | - | - |
| Host sets the word cloud topic.<br>`POST /api/{session_id}/host/wordcloud/topic` | `topic: string` | - |
| Host submits a word — same as participant but no scoring.<br>`POST /api/{session_id}/host/wordcloud/word` | `word: string` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Word cloud updated (same payload as participant)<br>`wordcloud_updated` | `words: dict[str, int]  # word → count`<br>`word_order: list[string]  # Words ordered newest first`<br>`topic: string` |

## Feature: Q&A

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant submits a Q&A question.<br>`POST /api/participant/qa/submit` | `text: string` | - |
| Participant upvotes a Q&A question.<br>`POST /api/participant/qa/upvote` | `question_id: string` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Q&A list changed (new question, upvote, edit, delete)<br>`qa_updated` | `questions: list[QAQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvote_count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`answered:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`timestamp:number`<br>`}]` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host clears all Q&A questions.<br>`POST /api/{session_id}/host/qa/clear` | - | - |
| Host deletes a question.<br>`DELETE /api/{session_id}/host/qa/question/{question_id}` | - | - |
| Host toggles a question's answered flag.<br>`PUT /api/{session_id}/host/qa/question/{question_id}/answered` | `answered?: bool` | - |
| Host edits a question's text.<br>`PUT /api/{session_id}/host/qa/question/{question_id}/text` | `text: string` | - |
| Host submits a Q&A question — no scoring.<br>`POST /api/{session_id}/host/qa/submit` | `text: string` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Q&A list changed (same structure as participant)<br>`qa_updated` | `questions: list[QAQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`author_uuid:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvoter_uuids:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`answered:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`timestamp:number`<br>`}]` |

## Feature: Code Review

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Update Selection, participant sets their selected lines (full replacement).<br>`PUT /api/participant/codereview/selection` | `lines?: list[int]` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Host opened a code snippet for review<br>`codereview_opened` | `snippet: string`<br>`language?: string` |
| Host closed the line selection phase<br>`codereview_selection_closed` | - |
| Host confirmed a line as problematic<br>`codereview_line_confirmed` | `line: int` |
| Code review removed by host<br>`codereview_cleared` | - |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host clears the code review.<br>`DELETE /api/{session_id}/host/codereview` | - | - |
| Host creates a code review session.<br>`POST /api/{session_id}/host/codereview` | `snippet: string`<br>`language?: string`<br>`smart_paste?: bool` | - |
| Host confirms a line as problematic and awards points.<br>`PUT /api/{session_id}/host/codereview/confirm-line` | `line: int` | `ok?: bool`<br>`confirmed_line: int` |
| Set Codereview Status, host closes the selection phase.<br>`PUT /api/{session_id}/host/codereview/status` | `open?: bool` | `ok?: bool`<br>`phase: string` |

### Host WS
| Message | Payload |
| --- | --- |
| Aggregated line selection counts (host-only)<br>`codereview_selections_updated` | `line_counts: dict[str, int]  # line number → count of participants who selected it` |

## Feature: Debate

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant submits a debate argument.<br>`POST /api/participant/debate/argument` | `text: string` | - |
| Participant picks a side (for/against).<br>`POST /api/participant/debate/pick-side` | `side: string` | - |
| Participant upvotes a debate argument.<br>`POST /api/participant/debate/upvote` | `argument_id: string` | - |
| Participant volunteers as champion for their side.<br>`POST /api/participant/debate/volunteer` | - | - |

### Participant WS
| Message | Payload |
| --- | --- |
| UUID-free debate state snapshot (participant-facing)<br>`debate_updated` | `statement?: string`<br>`phase?: 'side_selection' \| 'arguments' \| 'ai_cleanup' \| 'prep' \| 'live_debate' \| 'ended'`<br>`side_counts?: dict[str, int]  # Aggregate members per side ("for"/"against" → count). Replaces the old uuid→side map — this frame carries NO participant UUIDs.`<br>`arguments?: list[DebateArgument{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`side:'for' \| 'against'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`upvote_count:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`ai_generated:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`merged_into?:string`<br>`}]`<br>`champions?: dict[str, bool]  # "for"\|"against" → whether that side has claimed a champion (no uuid)`<br>`first_side?: string`<br>`round_index?: int`<br>`round_timer_seconds?: int`<br>`round_timer_started_at?: string` |
| A timed debate round started<br>`debate_timer` | `round_index: int`<br>`seconds: int`<br>`started_at: string` |
| `debate_round_ended` | - |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host launches a debate with a statement.<br>`POST /api/{session_id}/host/debate` | `statement: string` | - |
| Receive Ai Result, manual/skip AI result — host posts AI cleanup results directly.<br>`POST /api/{session_id}/host/debate/ai-result` | `merges?: list[DebateAiMerge{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`keep_id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`remove_ids?:list[string]`<br>`}]`<br>`cleaned?: list[DebateAiCleaned{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>`}]`<br>`new_arguments?: list[DebateAiNewArgument{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`side:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>`}]` | - |
| Host closes side selection; auto-assigns remaining participants.<br>`POST /api/{session_id}/host/debate/close-selection` | - | - |
| Host ends arguments phase; triggers AI cleanup in background.<br>`POST /api/{session_id}/host/debate/end-arguments` | - | - |
| Host ends the current round early.<br>`POST /api/{session_id}/host/debate/end-round` | - | - |
| Set First Side, host picks which side speaks first in live debate.<br>`POST /api/{session_id}/host/debate/first-side` | `side: string` | - |
| Force Assign, host force-assigns all unassigned participants.<br>`POST /api/{session_id}/host/debate/force-assign` | - | - |
| Host advances the debate to a specific phase.<br>`POST /api/{session_id}/host/debate/phase` | `phase: string` | `ok?: bool`<br>`phase: string` |
| Host resets all debate state.<br>`POST /api/{session_id}/host/debate/reset` | - | - |
| Host starts a timed round.<br>`POST /api/{session_id}/host/debate/round-timer` | `round_index: int`<br>`seconds: int` | - |

## Feature: Scores & Leaderboard

### Participant WS
| Message | Payload |
| --- | --- |
| One or more participants' scores changed<br>`scores_updated` | `scores: dict[str, int]  # opaque per-session score token → score. NOT keyed by UUID — each participant learns only its own token via GET /state (my_score_token) and reads scores[my_score_token]. The token cannot be replayed as an X-Participant-ID identity.` |
| Leaderboard overlay shown with top positions<br>`leaderboard_revealed` | `positions: list[LeaderboardPosition{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`rank:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`name:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`score:int`<br>`}]` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Show Leaderboard<br>`POST /api/{session_id}/host/leaderboard/show` | - | `entries: list[LeaderboardPosition{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`rank:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`name:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`score:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`universe?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`is_trainer?:bool`<br>`}]` |
| Reset Scores<br>`DELETE /api/{session_id}/host/scores` | - | - |

## Feature: Emoji Reactions

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Abcd Vote, tick or untick a letter of the reactions bar's A/B/C/D vote (several allowed); ticking also sends the letter as a reaction, separately: this only counts.<br>`POST /api/participant/emoji/abcd` | `letter: string  # 🇦, 🇧, 🇨 or 🇩`<br>`on?: bool  # true ticks the letter, false unticks it` | - |
| Emoji Reaction, participant sends an emoji reaction.<br>`POST /api/participant/emoji/reaction` | `emoji: string` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Cumulative emoji reaction counts for the current talk session<br>`emoji_counters_updated` | `counters: dict[str, int]  # Map of emoji character to total reaction count` |
| The reactions bar's A/B/C/D vote — ticks per letter (several per person), anonymous; it resets 5 minutes after the last tick<br>`abcd_poll_updated` | `counts: dict[str, int]  # Letter emoji (🇦 🇧 🇨 🇩) to how many ticked it; every letter present`<br>`voters: int  # How many ticked at least one letter (several allowed; a second tap unticks)`<br>`resets_in_s: int  # Seconds until the counts go back to zero, unless someone votes again` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Toggle Emoji Global, host flips the session-wide emoji master switch and persists it.<br>`POST /api/{session_id}/host/emoji/global-toggle` | - | `emoji_global_enabled: bool` |

### Host WS
| Message | Payload |
| --- | --- |
| Participant sent an emoji reaction — floating animation on host screen<br>`emoji_reaction` | `emoji: string` |

### Addons WS
| Message | Payload |
| --- | --- |
| Relay emoji reaction to desktop overlay for animation<br>`display_emoji` | `emoji: string  # Emoji character to animate`<br>`count: int  # Number of times to show the animation` |

## Feature: Paste & File Upload

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant pastes text to be seen by host.<br>`POST /api/participant/paste` | `text: string` | - |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Pastes, return all pending paste entries grouped by participant uuid.<br>`GET /api/{session_id}/host/pastes` | - | `pastes?: dict[str, list[PasteEntry{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>`}]]` |
| Mark Uploaded File Seen<br>`POST /api/{session_id}/host/uploads/seen` | `uuid: string`<br>`file_id: string` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Participant submitted a text paste<br>`paste_received` | `uuid: string  # Participant UUID who submitted the paste`<br>`id: string  # Paste ID`<br>`text: string` |
| Participant uploaded a file (daemon has downloaded it to session folder)<br>`file_uploaded` | `uuid: string  # Participant UUID who uploaded the file`<br>`id: string  # File ID`<br>`filename: string`<br>`size: int  # File size in bytes`<br>`disk_path: string  # Absolute path on the host's disk where the file was saved by the daemon` |

### Railway REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Download Uploaded File, daemon downloads a participant-uploaded file from Railway's temporary storage; called after Railway notifies the daemon via WebSocket that a new file is ready for download.<br>`GET /api/{session_id}/upload/{file_id}` | - | `application/octet-stream: string` |
| Acknowledge File Download, daemon confirms it has downloaded and persisted the file to local disk; railway deletes its temporary copy upon receiving this acknowledgement.<br>`POST /api/{session_id}/upload/{file_id}/ack` | `disk_path: string  # Absolute local path where the daemon saved the file.` | `ok?: bool` |

### Railway WS
| Message | Payload |
| --- | --- |
| Railway notifies daemon that a participant has uploaded a file<br>`file_ready_for_download` | `file_id: int`<br>`uuid: string  # Participant UUID who uploaded the file`<br>`filename: string`<br>`size: int  # File size in bytes`<br>`session_id: string` |

## Feature: Notes, Summary & Agenda

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Agenda, serve the agenda .docx as base64-encoded JSON (survives WS proxy).<br>`GET /api/participant/agenda` | - | `data: string`<br>`filename: string` |
| Get Notes<br>`GET /api/participant/notes` | - | `notes_content?: string` |
| Get Summary<br>`GET /api/participant/summary` | - | `points?: list[SummaryPoint{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`source:string`<br>`}]`<br>`raw_markdown?: string`<br>`updated_at?: string` |
| Get Wiki Day<br>`GET /api/participant/wiki/day` | - | `days?: list[int]`<br>`grey_past?: bool` |
| Wiki Done<br>`POST /api/participant/wiki/done` | `done: bool` | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`mine?: list[string]`<br>`done?: bool` |
| Star Wiki Note<br>`POST /api/participant/wiki/star` | `slug: string`<br>`starred: bool` | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`mine?: list[string]`<br>`done?: bool` |
| Get Wiki Stars<br>`GET /api/participant/wiki/stars` | - | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`mine?: list[string]`<br>`done?: bool` |
| Get Wiki Takeaways<br>`GET /api/participant/wiki/takeaways` | - | `slugs?: list[string]` |

### Participant WS
| Message | Payload |
| --- | --- |
| Notes file changed — mtime timestamp updated<br>`notes_updated` | `updated_at?: string  # ISO timestamp of notes file mtime` |
| A fresh addon-stamped snippet was appended to the session notes — toast it for copy (hand-typed notes lines are not broadcast)<br>`notes_appended` | `text: string  # The newly-appended snippet (bullet stripped, trimmed, addon source marker 🤖/📋 kept)`<br>`at: string  # ISO timestamp when the daemon observed the append` |
| AI summary file changed — mtime timestamp updated<br>`summary_updated` | `updated_at?: string  # ISO timestamp of ai-summary.md mtime` |
| Host scrolled the summary — followers scroll to the same bullet<br>`summary_scroll` | `block_key: string  # data-key of the top-level summary block at the top of the host's view`<br>`path?: list[int]  # Bullet indices from that block down to the anchor bullet`<br>`within?: number  # Fraction of the anchor already scrolled past the top of the host's view`<br>`summary_updated_at?: string  # Summary version the host had rendered` |
| Agenda .docx availability changed in the session folder<br>`agenda_updated` | `has_agenda?: bool  # Whether an agenda .docx is available in the session folder` |
| End-of-session participant feedback form link published or retracted<br>`feedback_form_updated` | `feedback_url?: string  # Published freeonlinesurveys URL, or null when cleared` |
| The session wiki was published from the session's wiki/ folder, or withdrawn<br>`wiki_updated` | `updated_at?: string  # ISO timestamp of the last successful publish; null hides the Wiki menu entry` |
| Host opened a note in the wiki graph's popover, or closed it — followers open the same note<br>`wiki_note` | `slug?: string  # Quartz simple slug of the open note (a path inside the wiki site, "/" for its root); null once the host closed it` |
| Host starred or un-starred a wiki note as a key takeaway — every graph shows the starred notes with a filled star and a golden glow<br>`wiki_takeaways` | `slugs?: list[string]  # Quartz simple slugs of every starred note, sorted (the whole set, not a delta)` |
| Host ticked the workshop days the wiki graph shows — every graph keeps only those days' notes (and those without a day, like Home)<br>`wiki_day` | `days?: list[int]  # The day numbers ticked, sorted, from each note's closing "Ziua N —" / "Day N —" line; empty shows every day`<br>`grey_past?: bool  # The host's "grey earlier" tick — while two days or more show, the notes taught only on an earlier day shine grey instead of gold; false shines every star gold` |
| A participant starred or un-starred a wiki note as interesting, the trainer revealed or hid everyone's stars, or cleared who is done — once revealed every graph shows how many starred each note, and the starred ones shine; while hidden each participant sees only their own stars, so the counts are left out (throttled to one per second)<br>`wiki_stars` | `counts?: dict[str, int]  # How many participants starred each note, by Quartz simple slug; notes nobody starred are left out. Counts only, never who (the whole map, not a delta). Empty while the stars are hidden`<br>`starrers?: int  # How many participants starred at least one note (a badge under the graph, confetti when it grows)`<br>`revealed?: bool  # Whether everyone sees everyone's stars; false while the trainer keeps them private (each participant sees only their own)`<br>`anyone_done?: bool  # Whether anyone clicked Done looking through the wiki this round; false (after the trainer's Clear, or a new round) means nobody is, so every participant's Done button goes back to "Done"` |
| Talk mode — the trainer moved, folded or edited in the session notes he has open in VS Code; followers scroll to his line<br>`talk_notes` | `revision?: int  # Bumps on every text change`<br>`text?: string  # The whole notes file when this message carries an edit; null for a cursor-only move`<br>`line?: int  # 0-based cursor line`<br>`selection?: {start_line?: int, start_char?: int, end_line?: int, end_char?: int}  # Non-empty text selection, 0-based, end exclusive`<br>`collapsed?: list[int]  # 0-based header lines of the regions the trainer has folded` |
| Talk mode — the trainer switched between presenting the slides and the notes; followers switch tab<br>`presenter_view` | `view: 'slides' \| 'notes'` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Host Notes, return current session notes content.<br>`GET /api/{session_id}/host/notes` | - | `notes_content?: string` |
| Get Host Summary, return summary points, raw markdown, and updated_at timestamp.<br>`GET /api/{session_id}/host/summary` | - | `points?: list[SummaryPoint{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`source:string`<br>`}]`<br>`raw_markdown?: string`<br>`updated_at?: string` |
| Highlight Summary, wrap a host-selected passage of ai-summary.md in <mark>, deterministically; race-safe against a concurrent AI editing the same file: the anchor is resolved against the current file at write time, or the request is rejected (409) if the passage moved/changed — so content is never scrambled.<br>`POST /api/{session_id}/host/summary/highlight` | `exact: string`<br>`prefix?: string`<br>`suffix?: string`<br>`start?: int`<br>`end?: int`<br>`base_rev?: string` | `status: string`<br>`updated_at?: string`<br>`reason?: string` |
| Talk Notes Report Local<br>`POST /notes/live` | `line?: int`<br>`selection?: TalkNotesSelection{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`start_line:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`start_char:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`end_line:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`end_char:int`<br>`}`<br>`collapsed?: list[int]`<br>`path: string`<br>`text?: string`<br>`focused?: bool` | `tracked: bool`<br>`need_text: bool` |
| Highlight Summary Local<br>`POST /summary/highlight` | `exact: string`<br>`prefix?: string`<br>`suffix?: string`<br>`start?: int`<br>`end?: int`<br>`base_rev?: string` | `status: string`<br>`updated_at?: string`<br>`reason?: string` |
| Summary Scroll Local<br>`POST /summary/scroll` | `block_key: string`<br>`path?: list[int]`<br>`within?: number`<br>`summary_updated_at?: string` | `block_key: string`<br>`path?: list[int]`<br>`within?: number`<br>`summary_updated_at?: string` |
| Wiki Day Local<br>`POST /wiki/day` | `days?: list[int]`<br>`grey_past?: bool` | `days?: list[int]`<br>`grey_past?: bool` |
| Wiki Done Clear Local<br>`POST /wiki/done/clear` | - | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`done_count?: int` |
| Wiki Note Local<br>`POST /wiki/note` | `slug?: string` | `slug?: string` |
| Wiki Reveal Local<br>`POST /wiki/reveal` | `revealed: bool` | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`done_count?: int` |
| Wiki Trainer Stars Local<br>`GET /wiki/stars` | - | `counts?: dict[str, int]`<br>`starrers?: int`<br>`revealed?: bool`<br>`done_count?: int` |
| Wiki Takeaway Local<br>`POST /wiki/takeaway` | `slug: string`<br>`starred: bool` | `slugs?: list[string]` |

### Host WS
| Message | Payload |
| --- | --- |
| Notes file changed — mtime timestamp updated<br>`notes_updated` | `updated_at?: string  # ISO timestamp of notes file mtime` |
| AI summary file changed — mtime timestamp updated<br>`summary_updated` | `updated_at?: string  # ISO timestamp of ai-summary.md mtime` |

### Railway WS
| Message | Payload |
| --- | --- |
| Railway instructs daemon to force-generate a summary immediately<br>`summary_force` | - |
| Railway instructs daemon to reset summary state entirely<br>`summary_full_reset` | - |

## Feature: Feedback

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Retract Feedback Form, idempotent: retracting nothing is not an error.<br>`DELETE /feedback-form` | - | `retracted: bool`<br>`url?: string` |
| Publish Feedback Form, host-machine-local, like /summary/highlight: called by the feedback-form skill on 127.0.0.1 once the FOS survey is cloned, retitled and published.<br>`POST /feedback-form` | `title: string`<br>`url: string` | `title: string`<br>`url: string`<br>`created_at: string` |

## Feature: Bug Reports

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant Bug Report, participant reports a bug / requests a feature — emailed straight to Victor; SECURITY NOTES - The recipient is env-only (NOTIFY_EMAIL); nothing in this request can steer where the mail goes; - The reporter's name is resolved SERVER-SIDE from the participant id, never taken from the body, so a report cannot be signed as somebody else; - The mail is plain text and every user-derived fragment that reaches the subject goes through header sanitisation, so neither HTML nor extra SMTP headers can be injected.<br>`POST /api/participant/misc/bug-report` | `text: string`<br>`diagnostics?: BugReportDiagnostics{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`view?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`user_agent?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`screen?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`url?:string`<br>`}`<br>`screenshot?: string` | - |

## Feature: Cross-cutting: Reload

### Participant WS
| Message | Payload |
| --- | --- |
| Daemon synced static files — browser should reload<br>Client should trigger full page reload to pick up new static assets.<br>`reload` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Daemon synced static files — browser should reload<br>Host client should trigger full page reload to pick up new static assets.<br>`reload` | - |

## Feature: Infrastructure

### Railway REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Delete a static asset from Railway, counterpart to /internal/upload-static; used by the daemon to remove files no longer in the source tree.<br>`POST /internal/delete-static` | `path: string` | `status: string`<br>`action: string  # "deleted" or "not_found".` |
| Upload a static asset to Railway, daemon pushes a static file (HTML/JS/CSS/etc.) into Railway's static/ directory so the latest UI can serve from production without a full Railway redeploy; path is validated against an allow-list of file extensions and traversal-safe.<br>`POST /internal/upload-static` | `path: string  # Path under static/ where the file should be written.`<br>`content_b64: string  # Base64-encoded file content (max 20MB decoded).` | `status: string`<br>`path: string`<br>`size: int` |

### Railway WS
| Message | Payload |
| --- | --- |
| Railway proxies a participant REST request to the daemon for processing<br>`proxy_request` | `id: string  # Correlation ID to match with proxy_response`<br>`method: string  # HTTP method (GET, POST, etc.)`<br>`path: string  # Request path forwarded from the participant`<br>`body?: string  # JSON-encoded request body`<br>`headers?: dict[str, string]  # Forwarded request headers`<br>`participant_id?: string  # UUID of the participant who made the original request`<br>`timeout?: number  # Seconds Railway will wait for proxy_response; daemon uses this (plus a small buffer) as the local HTTP timeout so slow endpoints (e.g. slides/check) don't time out prematurely.` |
| Daemon sends its build timestamp so Railway can detect version drift<br>`code_timestamp` | `timestamp: int  # Unix timestamp of the daemon build` |
| Daemon asks Railway to forward an event to all participants in the session<br>Wrapper message — inner event payload is a participant WS message<br>`broadcast` | `event: dict  # Participant WS message payload to broadcast` |
| Daemon returns the result of a proxied participant REST request<br>`proxy_response` | `id: string  # Correlation ID matching the original proxy_request`<br>`status: int  # HTTP status code`<br>`body: string  # Response body (JSON or plain text)`<br>`content_type: string  # MIME type of the response body` |
| Daemon keepalive ping to Railway<br>`daemon_ping` | - |

## Feature: Misc

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Files Md, return the per-session opened-files.md content with HTML comments stripped.<br>`GET /api/participant/files-md` | - | `raw_markdown: string`<br>`updated_at?: string` |
| Get Prompts, return the agent prompts intercepted this session, oldest first; they are read back out of the same session notes file the macOS addon appends them to (each stamped 🤖), so the room sees exactly what was sent to the agent — no second store to keep in sync with the notes.<br>`GET /api/participant/prompts` | - | `prompts: list[string]`<br>`updated_at?: string` |

## Feature: Aishare

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant adds a ranking item (and their 🔥 on it).<br>`POST /api/participant/aishare/item` | `question?: string`<br>`text: string  # the new item; the same text (case aside) just gets a 🔥` | `id: int` |
| Set Aishare Value, participant answers one question; the last value wins.<br>`POST /api/participant/aishare/value` | `question?: string`<br>`value: int  # slider: 0..100; choice: the option index; multi: bitmask of the ticked options (0 = none)`<br>`other?: string  # legacy: a single value under the question's "other" option, same as others=[other]`<br>`others?: list[string]  # the values ticked under the question's "other" option (typed by them or picked from others'), replacing the previous ones; null keeps them. On a multi, any value ticks "Other" too`<br>`hearts?: int  # multi: bitmask of the ❤️ favourite options, among the ticked ones (0 = none)`<br>`spread?: int  # slider: answer a range, value ± spread (clipped to 0..100); 0 = a single value again; null keeps the previous one` | - |
| Vote Aishare Item, participant 🔥 a ranking item (it burns them too), or takes it back.<br>`POST /api/participant/aishare/vote` | `question?: string`<br>`item: int`<br>`vote: int  # 1 = 🔥 (burns me too), 0 = take it back` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Host started the anonymous "how much AI is in your code" survey<br>Bare signal; participants jump to the Activity view and reset their own answers.<br>WS ordering guarantees aishare_updated arrives immediately after.<br>`aishare_opened` | - |
| AI-share snapshot — fires on start, reveal toggle, every answer and clear<br>Each result carries only `count` until the host reveals the answers (all at once, or that question alone); then `values` / `counts` too. Always anonymous.<br>`active=false` means the activity was cleared; hide the survey.<br>`aishare_updated` | `active: bool`<br>`revealed: bool`<br>`revealed_questions?: list[string]  # The questions the host revealed one by one (from the trainer's machine); there is no hiding one again`<br>`questions?: list[object]  # The survey, in the order participants answer it (one question appears after the previous one is answered)`<br>`results?: list[object]  # Anonymous per-question results (no names, no UUIDs), in question order` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Aishare, host snapshot fetch on tab activation; subsequent updates via WS.<br>`GET /api/{session_id}/host/aishare` | - | `active: bool`<br>`revealed: bool`<br>`questions: list[AiShareQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`kind:'slider' \| 'choice' \| 'multi' \| 'ranking'`<br>&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`host_options?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`host_option_of?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`other_option?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`other_presets?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`group?:AiShareOptionGroup{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`label:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`options:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`parent?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>&nbsp;&nbsp;&nbsp;&nbsp;`order?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`option_links?:list[AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`hint?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`low?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`high?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`reversed?:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`future?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`future_link?:AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>&nbsp;&nbsp;&nbsp;&nbsp;`links?:list[AiShareLink{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`url:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`tips?:dict[str, list[string]]`<br>`}]`<br>`results: list[AiShareResult{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`count?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`values?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`spans?:list[list[int]]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`counts?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`hearts?:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`others?:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`other_values?:list[AiShareOtherValue{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`count?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`items?:list[AiShareRankedItem{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`id:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`text:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`score?:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`custom?:bool`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>`}]` |
| Clear Aishare<br>`POST /api/{session_id}/host/aishare/clear` | - | - |
| Delete Aishare Item, moderation: drop a ranking item (a preset or one a participant added) with its votes.<br>`DELETE /api/{session_id}/host/aishare/items/{question}/{item_id}` | - | - |
| Reveal Aishare, show (or hide) everyone's answers to all participants.<br>`POST /api/{session_id}/host/aishare/reveal` | `revealed: bool` | - |
| Reveal Aishare Question, show one question's answers to all participants (the host walks through them one by one); there is no hiding it again.<br>`POST /api/{session_id}/host/aishare/reveal/{question}` | - | - |
| Start Aishare, open a fresh round and route every participant to the survey.<br>`POST /api/{session_id}/host/aishare/start` | - | - |

### Host WS
| Message | Payload |
| --- | --- |
| Host-only AI-share snapshot — always carries every answer<br>Sent exclusively to the host channel (notify_host), revealed or not.<br>`aishare_host_update` | `active: bool`<br>`revealed: bool`<br>`questions?: list[object]  # The survey, in the order participants answer it (one question appears after the previous one is answered)`<br>`results?: list[object]  # Anonymous per-question results (no names, no UUIDs), in question order` |

## Feature: Attendees

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Get Attendees Md, return the current `attendees.md` for the active session as Markdown text.<br>`GET /api/{session_id}/host/attendees.md` | - | `any` |

## Feature: Attention

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant rings the attention bell (no request body).<br>`POST /api/participant/bell` | - | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Host flipped the attention master switch — participants update live<br>Carries a boolean only (no UUIDs). Show/hide the bell button and the notification-permission indicator without reloading the page.<br>`attention_enabled` | `enabled: bool  # Whether the attention capability is now on` |
| Host broadcast a text notification to all participants<br>Carries free text + a timestamp only (no UUIDs). Rendered as a native OS Notification when permission is granted, otherwise an in-page toast; both paths play a sound.<br>`host_notification` | `text: string  # The host's notification message`<br>`at: string  # ISO-8601 timestamp when the daemon broadcast it` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Toggle Attention Global, host flips the session-wide attention master switch, persists it, and broadcasts the new state so every connected participant updates live.<br>`POST /api/{session_id}/host/attention/global-toggle` | - | `attention_enabled: bool` |
| Send Host Notification, host broadcasts a text notification to all participants (Direction A).<br>`POST /api/{session_id}/host/attention/notify` | `text: string` | - |

### Host WS
| Message | Payload |
| --- | --- |
| Participant rang the attention bell — optional host-screen render<br>`bell_rung` | `caller: string  # Resolved display name of the participant who rang (never a UUID; "Someone" when unknown)`<br>`anonymous?: bool  # True when the ringer joined via the auto-assign path (no typed name); defaults to false` |

### Addons WS
| Message | Payload |
| --- | --- |
| Participant rang the attention bell — overlay alerts the host<br>Fire-and-forget, best-effort. If the overlay is not connected the daemon logs the drop and still returns success to the participant.<br>On receipt the overlay plays a bell sound and shows a persistent, hover-dismissible bottom-left card reading "🔔 [caller] is calling you".<br>`bell_ring` | `caller: string  # Resolved display name of the ringing participant (never the raw UUID when a name is known)` |

## Feature: Files

### Participant WS
| Message | Payload |
| --- | --- |
| Number of files opened this session changed<br>`files_count_updated` | `count: int` |

## Feature: Fx

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Fx Fire, press the selected tile, if the presser holds the button and all the brakes are off.<br>`POST /api/participant/fx/fire` | - | `fired: bool`<br>`reason: string`<br>`ready_in_seconds: int` |
| Fx Info, what one participant's page renders: whether they hold the button, and what shape it is in.<br>`GET /api/participant/fx/info` | - | `granted: bool`<br>`tile_n: int`<br>`label: string`<br>`effect?: string`<br>`enabled: bool`<br>`cooldown_seconds: int`<br>`ready_in_seconds: int`<br>`effects_up: bool`<br>`tile_available: bool` |

### Participant WS
| Message | Payload |
| --- | --- |
| Something about the FX button moved — re-read your own /info<br>Deliberately empty. Broadcast to the whole room, so it cannot name who was granted or revoked without breaking the no-UUID-to-participants invariant; each page asks about itself via `GET /api/participant/fx/info` with its own X-Participant-ID.<br>Sent on grant, revoke, grant-all, revoke-all, master toggle, tile change and cooldown change.<br>`fx_changed` | - |
| The shared FX lever just fired — every granted button greys out<br>There is one cooldown for the whole room, not one per grantee, so a press by anyone has to grey out everyone else's button — otherwise the other grantees discover the cooldown only by pressing into it.<br>Says how long, never who. No UUIDs.<br>`fx_cooling` | `ready_in_seconds: int  # Seconds until the button works again, for anyone` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Fx Catalog, the 91 tiles, read live from the Mac; built at request time rather than kept in a list here: adding a tile is a JSON entry plus an image in another repo, and a hand-maintained copy would be wrong by the next workshop; A closed soundboard is an empty catalog, not an error — the popover says so itself.<br>`GET /api/{session_id}/host/fx/catalog` | - | `tiles: list[FxTile{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`n:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`label:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`effect?:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`image:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`has_effect:bool`<br>`}]` |
| Fx Set Cooldown, change how often the room may pull the lever.<br>`POST /api/{session_id}/host/fx/cooldown` | `seconds: int` | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Grant, hand the button to one participant.<br>`POST /api/{session_id}/host/fx/grant` | `participant_id: string` | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Grant All, hand the button to the whole roster; the roster, not just whoever is online this second: someone who steps out and comes back would otherwise find their button gone for reasons nobody could explain; the cooldown is what keeps this survivable — see `cooldown_remaining`.<br>`POST /api/{session_id}/host/fx/grant-all` | - | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Revoke, take it back from one participant; their press count survives: it is the session's record of what happened, not a property of the grant, and re-granting someone must not silently reset how many times they have already leaned on it.<br>`POST /api/{session_id}/host/fx/revoke` | `participant_id: string` | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Revoke All, take the button away from everyone — the panic button for the panic button.<br>`POST /api/{session_id}/host/fx/revoke-all` | - | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx State, everything the footer badge, its popover and the roster's toggles render.<br>`GET /api/{session_id}/host/fx/state` | - | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Test, fire the selected tile from the host page; deliberately ignores every brake: you check the wiring precisely when the switch is off and nobody is granted, and a cooldown meant for the room should not make the trainer wait; it does not start a cooldown either — testing must not take the lever away from the room; it is also not counted against anybody: the counters answer "who is leaning on this", and the trainer testing his own soundboard is not an answer to that; this is also the room's only recovery path once a real press has failed: /info trusts the last actual attempt over the ping (see _effects_reachable()), so after a failure the participants' buttons stay disabled until a Test from here proves the wiring works again.<br>`POST /api/{session_id}/host/fx/test` | - | `fired: bool`<br>`reason: string`<br>`ready_in_seconds: int` |
| Fx Set Tile, bind the button to a different tile.<br>`POST /api/{session_id}/host/fx/tile` | `n: int` | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |
| Fx Toggle, arm or disarm every grant at once, without touching who holds one.<br>`POST /api/{session_id}/host/fx/toggle` | - | `enabled: bool`<br>`tile_n: int`<br>`tile_label: string`<br>`effect?: string`<br>`cooldown_seconds: int`<br>`last_fired_at?: number`<br>`effects_up: bool`<br>`granted: list[string]`<br>`press_counts: dict[str, int]` |

### Host WS
| Message | Payload |
| --- | --- |
| A granted participant pressed the FX button<br>`caller` is a resolved display name, never the raw UUID rendered as a name; an unknown or unnamed presser is "Someone".<br>`uuid` rides alongside it because this is a HOST frame, where UUIDs are expected — the roster needs a key to bump the right row's counter.<br>`fx_fired` | `tile_n: int`<br>`label: string`<br>`at: number  # Unix timestamp (time.time()) when the tile was pressed`<br>`caller?: string  # Resolved display name of whoever pressed the button ("Someone" when unknown)`<br>`anonymous?: bool  # Whether that participant joined anonymously`<br>`uuid?: string  # The presser's participant UUID (host channel only — keys the roster row)`<br>`count?: int  # How many times that participant has pressed it this session` |

### Addons WS
| Message | Payload |
| --- | --- |
| Someone pulled the secret FX link — overlay names who pressed it<br>Fire-and-forget, best-effort. A closed overlay never fails the press — the participant is still told it fired.<br>Sent only after the press itself succeeded, on the *other* edge to the Mac (HTTP `GET :55123/press/<n>`). A refused press (disabled / cooling / unknown tile / effects down) sends nothing.<br>`caller` is a display name resolved by the daemon from the UUID the FX page reads out of its own localStorage. Never a raw UUID: an unknown, unnamed or absent holder is "Someone".<br>On receipt the overlay shows a red bottom-center tab reading "[caller]" — the name alone, no glyph and no tile — that rises, holds 3s and falls away. No chime, and no tile name: the tile's own sound is already playing, so the tab carries only what the room cannot supply.<br>`fx_fired` | `caller: string  # Resolved display name of whoever pressed the button ("Someone" when unknown)`<br>`anonymous?: bool  # Whether that participant joined anonymously` |

## Feature: Host-Machine

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Claim Trainer, grant the trainer identity to a UUID running on this machine; registration arrives over a different path (browser -> Railway -> WS -> daemon) than this loopback call, so the two race; both orders must work: this handler renames an already-registered UUID, and register consults trainer_pids for a UUID that claimed first.<br>`POST /api/host-machine/claim-trainer` | `participant_id: string` | `granted: bool`<br>`display_name: string` |

## Feature: Intellij

### Addons WS
| Message | Payload |
| --- | --- |
| The daemon's answer to git_file_check (same gates as recording, nothing written)<br>`git_file_check_result` | `id: string`<br>`listed: bool  # true only when git_file_opened for it would reach opened-files.md` |
| Currently open file in IntelliJ changed<br>`git_file_opened` | `url: string  # Git remote URL of the project`<br>`branch: string  # Current git branch`<br>`file: string  # Filename of the open file`<br>`file_url?: string  # Full GitHub/GitLab URL to the file (omitted when filename is ambiguous)` |
| Would this opened file be listed? Asked before the Mac offers its pill<br>`git_file_check` | `id: string  # Request id, echoed in git_file_check_result`<br>`url: string  # Git remote URL of the project`<br>`file: string  # Repo-relative path of the open file` |

## Feature: Materials Zip

### Railway REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Upload the session materials archive (or report a build failure), sent by the daemon in response to a build_materials_zip WS push; carries either the zipped session folder (file + filename) or an error field describing why the build failed; railway caches the archive and serves it at GET /{session_id}/api/materials/zip for participants whose firewall blocks Google Drive; streamed to disk with a 25 MB ceiling; an error payload leaves any previously cached archive untouched; railway then adds the PDF of each deck named in `decks` from its own slides cache, as slides/<filename> (up to 100 MB in total); a deck not cached yet is left out and fetched from Google Drive in the background for the next build.<br>`POST /api/materials/zip/upload` | `session_id: string  # Session the archive belongs to; used as the cache filename.`<br>`file?: string  # Zipped session folder. Omitted when reporting an error.`<br>`filename?: string  # Participant-facing filename, e.g. "2026-07-27..29 Course@Client.zip".`<br>`error?: string  # Build failure message (missing session folder, size guard tripped). Mutually exclusive with file; lets waiting participants fail fast instead of sitting out the 20s build timeout.`<br>`decks?: string  # JSON array of the decks shown for at least 2 minutes this session, most-viewed first: [{"slug", "filename", "drive_export_url"}]. The slug names the PDF in Railway's slides cache; filename (e.g. "Agentic Engineering.pdf") is its name inside the archive.` | `ok: bool  # True when an archive was stored, false when an error was recorded.`<br>`size?: int  # Stored archive size in bytes.`<br>`filename?: string`<br>`decks?: list[string]  # Filenames of the deck PDFs added to the archive.` |

### Railway WS
| Message | Payload |
| --- | --- |
| Railway asks the daemon to build and upload the session materials archive<br>Sent when a participant requests GET /{session_id}/api/materials/zip and Railway has no fresh cached archive. The daemon zips its local session folder and POSTs the result to /api/materials/zip/upload. Concurrent participant requests are deduplicated by Railway, so this is sent once per build, not once per click.<br>`build_materials_zip` | `session_id: string  # Active session id the archive is built for` |

## Feature: Paste

### Addons WS
| Message | Payload |
| --- | --- |
| A participant sent text from the Participant View — overlay offers it to copy<br>Fire-and-forget, best-effort. The host panel gets the same paste over its own channel, so a closed overlay loses nothing.<br>`sender` is a display name resolved by the daemon; never a raw UUID — an unknown or unnamed participant is "Someone".<br>On receipt the overlay raises a bottom-left pill "From [sender]: [first line]" with two buttons: Copy & Dismiss (puts the full text on the clipboard, then the pill leaves) and Copy & Send to all (copies it AND appends it to the session notes file as a "- 📋 [text]" line, which reaches every participant, then the pill leaves; if the notes write fails it stays, copied, for a retry). No countdown: it stays until acted on, one pill per paste.<br>`paste_received` | `sender: string  # Resolved display name of the participant ("Someone" when unknown)`<br>`text: string  # The full pasted text (max 100 KB)` |

## Feature: Prompts

### Participant WS
| Message | Payload |
| --- | --- |
| Number of agent prompts intercepted this session changed<br>Sourced from the 🤖-stamped lines of the session notes file; moves when the trainer confirms a captured prompt.<br>`prompts_count_updated` | `count: int` |

## Feature: Quiz

### Participant REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Participant casts a vote. Votes are mutable while the quiz is open: re-submitting overwrites the prior selection and updates voted_at.<br>`POST /api/participant/quiz/vote` | `options: list[int]` | - |

### Participant WS
| Message | Payload |
| --- | --- |
| Quiz opened for voting<br>Participants can vote only while quiz is open.<br>`quiz_opened` | `quiz: Quiz{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`id:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]  # Quiz options as plain text strings`<br>&nbsp;&nbsp;&nbsp;&nbsp;`multi:bool`<br>`}` |
| Voting closed by host<br>`quiz_ended` | - |
| Host revealed correct answers<br>Participants use correct_indices (0-based) to highlight correct options in the UI.<br>`quiz_correct_revealed` | `correct_indices: list[int]  # 0-based indices of correct options` |
| Quiz removed by host<br>`quiz_cleared` | - |
| Host started a countdown timer for the quiz<br>`quiz_end_countdown_started` | `seconds: int`<br>`started_at: string` |

### Host REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Host deletes the current quiz.<br>`DELETE /api/{session_id}/host/quiz` | - | - |
| Get Quiz State, return full quiz state for host quiz tab.<br>`GET /api/{session_id}/host/quiz` | - | `id?: string`<br>`question?: string`<br>`options?: list[string]`<br>`multi?: bool`<br>`correct_count?: int`<br>`end_timer_seconds?: int`<br>`end_timer_started_at?: string`<br>`correct_indices?: list[int]`<br>`quiz_running: bool`<br>`votes: dict[str, HostQuizVote{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`option_indices:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`voted_at:string`<br>`}]`<br>`queue: QuizQueueStatus{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`pending:int`<br>&nbsp;&nbsp;&nbsp;&nbsp;`items:list[QueuedQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`correct_indices:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`current?:QueuedQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;`correct_indices:list[int]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`}`<br>`}` |
| Host reveals correct answers and awards scores.<br>`PUT /api/{session_id}/host/quiz/correct` | `correct_indices: list[int]` | - |
| Host ends the quiz.<br>`POST /api/{session_id}/host/quiz/end` | - | - |
| Host starts a countdown timer to end the quiz.<br>`POST /api/{session_id}/host/quiz/end/timer` | `seconds?: int` | - |
| Create Quiz, host manually creates and immediately opens a new quiz.<br>`POST /api/{session_id}/host/quiz/manual/submit` | `question: string`<br>`options: list[string]`<br>`multi: bool`<br>`correct_count?: int` | - |
| Clear Queue<br>`DELETE /api/{session_id}/host/quiz/queue` | - | - |
| Submit Questions, replace the entire quiz queue with the submitted questions.<br>`POST /api/{session_id}/host/quiz/queue` | `questions: list[QuizQueueQuestion{`<br>&nbsp;&nbsp;&nbsp;&nbsp;`question:string`<br>&nbsp;&nbsp;&nbsp;&nbsp;`options:list[string]`<br>&nbsp;&nbsp;&nbsp;&nbsp;`correct_indices:list[int]`<br>`}]` | - |
| Remove From Queue<br>`DELETE /api/{session_id}/host/quiz/queue/{index}` | - | - |

### Host WS
| Message | Payload |
| --- | --- |
| Quiz queue changed — host should GET /quiz/queue to refresh<br>`quiz_queue_updated` | - |
| Real-time vote tally while quiz is open<br>Host-only event; participants do not receive live vote tallies.<br>Only total voted count is sent to avoid influencing participants.<br>`vote_update` | `voted_count: int  # total number of participants who have voted so far` |

## Feature: Wiki

### Railway REST
| Endpoint | Request | Response |
| --- | --- | --- |
| Publish the session wiki (a static Quartz site built by the daemon), sent by the daemon whenever the session folder's wiki/ vault has changed and settled (and again, with the cached build, after a Railway reconnect); replaces the session's site, deletes every other session's, and serves it to participants of the ACTIVE session only at GET /{session_id}/wiki/{path} (the old /wiki-site/ links redirect there); zip-slip paths are refused; 40 MB zip / 150 MB unpacked ceiling.<br>`POST /api/wiki/upload` | `session_id: string  # Active session the site belongs to (alphanumeric).`<br>`file: string  # Zipped Quartz output folder.` | `ok: bool`<br>`files?: int  # Number of files unpacked.` |

"""Final holdout space m8_sp_21 (cold-region seed bank, lookalike Song Ning / Song Ningyuan)."""

from __future__ import annotations

from typing import Any

from eval.m8_final.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_21"


def build_space_21() -> dict[str, Any]:
    raw_notes = [
        note("m8_s21_n001", "2022年9月我在哈尔滨南岗区常住，在农研所跟进抗寒育种。", "2022-09-12T09:00:00+08:00"),
        note("m8_s21_n002", "2025年5月我搬到长春净月区定居，现在常住长春。", "2025-05-16T10:00:00+08:00"),
        note("m8_s21_n003", "补录旧住址：2020年4月我在沈阳和平区住了整整一年。", "2020-04-10T10:00:00+08:00", created_at="2026-05-20T09:00:00+08:00"),
        note("m8_s21_n004", "2022年10月我进入松花农研所担任田间试验员。", "2022-10-08T09:30:00+08:00"),
        note("m8_s21_n005", "2025年6月起我调入北林种质库担任寒地作物保藏员。", "2025-06-05T14:00:00+08:00"),
        note("m8_s21_n006", "家里养了两只陆龟，大的叫青苔，小的叫砾石。", "2025-11-12T18:00:00+08:00"),
        note("m8_s21_n007", "冬季滑雪我习惯去长白山北坡中级道，但遇零下二十五度以下寒潮改在室内恒温跑道慢跑。", "2026-01-14T15:00:00+08:00"),
        note("m8_s21_n008", "整理实验样本台账我偏好用双栏纸质手账，不过跨所联审必须同步电子表格。", "2026-02-09T11:20:00+08:00"),
        note("m8_s21_n009", "低温保藏专家宋宁常住吉林市船营区，负责种子液氮冻存。", "2026-01-20T10:00:00+08:00"),
        note("m8_s21_n010", "宋宁冬季野外采样偏好穿羊毛抓绒内胆，但进入液氮库严禁穿普通化纤衣物。", "2026-01-21T16:00:00+08:00"),
        note("m8_s21_n011", "土壤化学师宋宁远常住呼和浩特赛罕区，主攻盐碱地改良。", "2026-02-14T13:30:00+08:00"),
        note("m8_s21_n012", "宋宁远喝热饮偏爱咸味蒙古奶茶，但早晨空腹时绝不喝浓砖茶。", "2026-02-15T09:40:00+08:00"),
        note("m8_s21_n013", "12月31日下午四点半前我必须核验低温种质库液氮液位年报，目前卡在三号冷罐压力表尚未复校。", "2026-12-27T10:15:00+08:00"),
        note("m8_s21_n014", "黑土样方水分标定归档已经在12月16日完成入库。", "2026-12-16T17:00:00+08:00"),
        note("m8_s21_n015", "严明原定安排的松原湿地冬季候鸟联测因暴雪封道已正式取消不去了。", "2026-12-22T11:00:00+08:00"),
        note("m8_s21_n016", "严明需在2027年1月10日下午五点前编印东北大豆种质目录修订稿，现在等育种组补齐抗倒伏评级表。", "2026-12-28T14:00:00+08:00"),
        note("m8_s21_n017", "2026年9月12日我在长白山自然保护区采集到十二份野生红松球果样本并全部入库编号。", "2026-09-12T18:30:00+08:00"),
        note("m8_s21_n018", "或许明年夏天去延吉做林下参调研，目前申报还没批下来。", "2026-12-18T15:00:00+08:00"),
        note("m8_s21_n019", "旧冷库机械挂锁编号9642，已经拆除停用。", "2025-04-01T10:00:00+08:00", forgotten=True),
        note("m8_s21_n020", "野外采样换了新款四驱越野车停在西门车棚，旧采样车牌黑A804已报废注销。", "2026-07-08T12:00:00+08:00", spans=["旧采样车牌黑A804"]),
        note("m8_s21_n021", "2025年林区秋季临时科考证已于2025年10月31日到期失效。", "2025-08-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e1 = ev_exact(nm, "m8_s21_n001", "2022年9月我在哈尔滨南岗区常住")
    e2 = ev_exact(nm, "m8_s21_n002", "2025年5月我搬到长春净月区定居")
    e3 = ev_exact(nm, "m8_s21_n003", "2020年4月我在沈阳和平区住了整整一年")
    e4 = ev_exact(nm, "m8_s21_n004", "2022年10月我进入松花农研所担任田间试验员")
    e5 = ev_exact(nm, "m8_s21_n005", "2025年6月起我调入北林种质库担任寒地作物保藏员")

    memories = [
        mem("m8_s21_m001", "semantic", "当前居住地：长春净月区", "我目前常住在长春净月区",
            {"subject": "user", "predicate": "residence", "value": "长春净月区"}, [e3, e1, e2],
            "2025-05-16T10:00:00+08:00", created_at="2022-09-12T09:00:00+08:00", key="user:residence", version=3),
        mem("m8_s21_m002", "semantic", "当前工作单位：北林种质库", "我目前在北林种质库担任寒地作物保藏员",
            {"subject": "user", "predicate": "workplace", "value": "北林种质库", "role": "寒地作物保藏员"}, [e4, e5],
            "2025-06-05T14:00:00+08:00", created_at="2022-10-08T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s21_m003", "semantic", "宠物陆龟青苔与砾石", "家里养了两只陆龟，大的叫青苔，小的叫砾石",
            {"subject": "user", "predicate": "pet", "value": "陆龟青苔和砾石"},
            [ev_exact(nm, "m8_s21_n006", "家里养了两只陆龟，大的叫青苔，小的叫砾石")], "2025-11-12T18:00:00+08:00", key="user:pet"),
        mem("m8_s21_m004", "preference", "冬季滑雪运动偏好", "冬季滑雪习惯去长白山北坡中级道，零下二十五度以下寒潮改在室内恒温跑道慢跑",
            {"subject": "user", "target": "长白山北坡中级道滑雪", "polarity": "positive", "attitude": "习惯去",
             "conditions": ["冬季滑雪时"], "exceptions": ["零下二十五度以下寒潮改在室内恒温跑道慢跑"]},
            [ev_exact(nm, "m8_s21_n007", "冬季滑雪我习惯去长白山北坡中级道，但遇零下二十五度以下寒潮改在室内恒温跑道慢跑")],
            "2026-01-14T15:00:00+08:00", key="user:pref:ski"),
        mem("m8_s21_m005", "preference", "样本台账记录习惯", "整理实验样本台账偏好用双栏纸质手账，跨所联审必须同步电子表格",
            {"subject": "user", "target": "双栏纸质手账", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["整理实验样本台账时"], "exceptions": ["跨所联审必须同步电子表格"]},
            [ev_exact(nm, "m8_s21_n008", "整理实验样本台账我偏好用双栏纸质手账，不过跨所联审必须同步电子表格")],
            "2026-02-09T11:20:00+08:00", key="user:pref:ledger"),
        mem("m8_s21_m006", "semantic", "宋宁居住地与职务", "宋宁常住吉林市船营区，是负责种子液氮冻存的低温保藏专家",
            {"subject": "宋宁", "predicate": "residence", "value": "吉林市船营区", "role": "低温保藏专家（种子液氮冻存）"},
            [ev_exact(nm, "m8_s21_n009", "低温保藏专家宋宁常住吉林市船营区，负责种子液氮冻存")], "2026-01-20T10:00:00+08:00", key="songning:profile"),
        mem("m8_s21_m007", "preference", "宋宁冬季着装偏好", "宋宁冬季野外采样偏好穿羊毛抓绒内胆，进液氮库严禁穿普通化纤衣物",
            {"subject": "宋宁", "target": "羊毛抓绒内胆", "polarity": "positive", "attitude": "偏好穿",
             "conditions": ["冬季野外采样时"], "exceptions": ["进入液氮库严禁穿普通化纤衣物"]},
            [ev_exact(nm, "m8_s21_n010", "宋宁冬季野外采样偏好穿羊毛抓绒内胆，但进入液氮库严禁穿普通化纤衣物")],
            "2026-01-21T16:00:00+08:00", key="songning:pref:wear"),
        mem("m8_s21_m008", "semantic", "宋宁远居住地与职务", "宋宁远常住呼和浩特赛罕区，是主攻盐碱地改良的土壤化学师",
            {"subject": "宋宁远", "predicate": "residence", "value": "呼和浩特赛罕区", "role": "土壤化学师（盐碱地改良）"},
            [ev_exact(nm, "m8_s21_n011", "土壤化学师宋宁远常住呼和浩特赛罕区，主攻盐碱地改良")], "2026-02-14T13:30:00+08:00", key="songningyuan:profile"),
        mem("m8_s21_m009", "preference", "宋宁远热饮偏好", "宋宁远喝热饮偏爱咸味蒙古奶茶，早晨空腹时不喝浓砖茶",
            {"subject": "宋宁远", "target": "咸味蒙古奶茶", "polarity": "positive", "attitude": "偏爱",
             "conditions": ["喝热饮时"], "exceptions": ["早晨空腹时绝不喝浓砖茶"]},
            [ev_exact(nm, "m8_s21_n012", "宋宁远喝热饮偏爱咸味蒙古奶茶，但早晨空腹时绝不喝浓砖茶")], "2026-02-15T09:40:00+08:00", key="songningyuan:pref:drink"),
        mem("m8_s21_m010", "task", "核验种质库液氮液位年报", "12月31日16:30前核验低温种质库液氮液位年报，阻塞项为三号冷罐压力表尚未复校",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T16:30:00+08:00", "due_expression": "12月31日下午四点半",
             "blockers": ["三号冷罐压力表尚未复校"]},
            [ev_exact(nm, "m8_s21_n013", "12月31日下午四点半前我必须核验低温种质库液氮液位年报，目前卡在三号冷罐压力表尚未复校")],
            "2026-12-27T10:15:00+08:00", key="task:ln2_report"),
        mem("m8_s21_m011", "task", "黑土样方水分标定归档", "黑土样方水分标定归档已完成入库",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s21_n014", "黑土样方水分标定归档已经在12月16日完成入库")], "2026-12-16T17:00:00+08:00", key="task:soil_moisture"),
        mem("m8_s21_m012", "task", "松原湿地冬季候鸟联测", "严明负责的松原湿地冬季候鸟联测因暴雪封道已取消",
            {"assignee": "严明", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s21_n015", "严明原定安排的松原湿地冬季候鸟联测因暴雪封道已正式取消不去了")], "2026-12-22T11:00:00+08:00", key="task:bird_survey"),
        mem("m8_s21_m013", "task", "编印东北大豆种质目录修订稿", "严明需在2027-01-10 17:00前编印东北大豆种质目录修订稿，等育种组补齐抗倒伏评级表",
            {"assignee": "严明", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-10T17:00:00+08:00", "due_expression": "2027年1月10日下午五点",
             "blockers": ["等育种组补齐抗倒伏评级表"]},
            [ev_exact(nm, "m8_s21_n016", "严明需在2027年1月10日下午五点前编印东北大豆种质目录修订稿，现在等育种组补齐抗倒伏评级表")],
            "2026-12-28T14:00:00+08:00", key="task:soy_catalog"),
        mem("m8_s21_m014", "episodic", "长白山野生红松球果采样入库", "2026-09-12在长白山自然保护区采集十二份野生红松球果样本并入库编号",
            {"subject": "user", "event_summary": "采集野生红松球果样本", "location": "长白山自然保护区", "outcome": "采集十二份并入库编号"},
            [ev_exact(nm, "m8_s21_n017", "2026年9月12日我在长白山自然保护区采集到十二份野生红松球果样本并全部入库编号")],
            "2026-09-12T18:30:00+08:00", key="ep:pine_cones"),
        mem("m8_s21_m015", "semantic", "待定延吉林下参调研", "或许明年夏天去延吉做林下参调研（未批复）",
            {"subject": "user", "predicate": "field_plan", "value": "延吉林下参调研"},
            [ev_exact(nm, "m8_s21_n018", "或许明年夏天去延吉做林下参调研，目前申报还没批下来")],
            "2026-12-18T15:00:00+08:00", key="user:yanji_tentative", akind="uncertain"),
        mem("m8_s21_m016", "semantic", "旧冷库机械挂锁编号", "旧冷库机械挂锁编号9642",
            {"subject": "user", "predicate": "padlock_code", "value": "9642"},
            [ev_exact(nm, "m8_s21_n019", "旧冷库机械挂锁编号9642")], "2025-04-01T10:00:00+08:00", key="user:old_padlock"),
        mem("m8_s21_m017", "semantic", "野外采样越野车停放位置", "新款四驱越野车停在西门车棚",
            {"subject": "user", "predicate": "vehicle_parking", "value": "西门车棚"},
            [ev_exact(nm, "m8_s21_n020", "新款四驱越野车停在西门车棚")], "2026-07-08T12:00:00+08:00", key="user:sampling_suv"),
        mem("m8_s21_m018", "semantic", "2025年林区秋季科考证", "2025年林区秋季临时科考证",
            {"subject": "user", "predicate": "field_permit", "value": "2025秋季临时科考证",
             "valid_from": "2025-08-01T00:00:00+08:00", "valid_until": "2025-10-31T23:59:59+08:00"},
            [ev_exact(nm, "m8_s21_n021", "2025年林区秋季临时科考证已于2025年10月31日到期失效")],
            "2025-08-01T09:00:00+08:00", key="user:permit_2025"),
    ]

    versions = [
        ver("m8_s21_m001", 1, "当前居住地：哈尔滨南岗区", "2022年在哈尔滨南岗区常住",
            {"subject": "user", "predicate": "residence", "value": "哈尔滨南岗区"}, [e1], "2022-09-12T09:00:00+08:00", "created"),
        ver("m8_s21_m001", 2, "当前居住地：长春净月区", "目前常住在长春净月区",
            {"subject": "user", "predicate": "residence", "value": "长春净月区"}, [e1, e2], "2025-05-16T10:00:00+08:00", "moved"),
        ver("m8_s21_m001", 3, "当前居住地：长春净月区", "目前常住在长春净月区",
            {"subject": "user", "predicate": "residence", "value": "长春净月区"}, [e1, e2, e3], "2026-05-20T09:00:00+08:00", "Historical backfill (2020)"),
        ver("m8_s21_m002", 1, "当前工作单位：松花农研所", "2022年在松花农研所担任田间试验员",
            {"subject": "user", "predicate": "workplace", "value": "松花农研所", "role": "田间试验员"}, [e4], "2022-10-08T09:30:00+08:00", "created"),
        ver("m8_s21_m002", 2, "当前工作单位：北林种质库", "目前在北林种质库担任寒地作物保藏员",
            {"subject": "user", "predicate": "workplace", "value": "北林种质库", "role": "寒地作物保藏员"}, [e4, e5], "2025-06-05T14:00:00+08:00", "job_change"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}

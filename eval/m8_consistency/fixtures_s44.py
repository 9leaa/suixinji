"""Consistency space m8_sp_44 (hydroponics & vinyl turntable repair, He Yang / He Yangming)."""

from __future__ import annotations

from typing import Any

from eval.m8_consistency.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_44"


def build_space_44() -> dict[str, Any]:
    raw_notes = [
        note("m8_s44_n001", "2020年4月我在潍坊奎文区常住，跟进智能连栋大棚温控。", "2020-04-12T09:00:00+08:00"),
        note("m8_s44_n002", "2024年8月我搬到威海环翠区定居，现在常住威海。", "2024-08-18T10:20:00+08:00"),
        note("m8_s44_n003", "2021年3月我入职齐鲁设施农业中心担任灌溉助理。", "2021-03-07T09:30:00+08:00"),
        note("m8_s44_n004", "2024年9月起我加入胶东无土栽培试验站担任营养液配方师。", "2024-09-09T14:00:00+08:00"),
        note("m8_s44_n005", "2021年5月时我业余沉迷夜间台球斯诺克。", "2021-05-15T21:00:00+08:00"),
        note("m8_s44_n006", "2025年2月起我改玩海边风筝冲浪，不过风力不足三级时改练桨板静水巡航。", "2025-02-23T15:30:00+08:00"),
        note("m8_s44_n007", "2026年9月10日我短期出差赴日照参加设施园艺博览会三天，带回六套滴箭灌溉样品。", "2026-09-10T18:00:00+08:00"),
        note("m8_s44_n008", "家里北窗台种了三盆多肉玉露，每周喷雾补水一次。", "2025-11-04T10:00:00+08:00"),
        note("m8_s44_n009", "我考取并持有二级农艺师职称证书。", "2025-07-11T11:30:00+08:00"),
        note("m8_s44_n010", "温室自控工程师贺阳常住淄博张店区，负责大棚环境闭环控制。", "2026-01-08T10:00:00+08:00"),
        note("m8_s44_n011", "贺阳调控大棚补光偏好红蓝双波段LED，但育苗期改用全光谱柔和白光。", "2026-01-09T14:40:00+08:00"),
        note("m8_s44_n012", "黑胶唱机技师贺阳明常住东营东营区，专修古董直驱唱盘。", "2026-02-03T13:00:00+08:00"),
        note("m8_s44_n013", "贺阳明调校直驱唱盘偏好频闪测速盘配针压计，但遇老式皮带盘必须先更换硅胶传动带。", "2026-02-04T16:20:00+08:00"),
        note("m8_s44_n014", "12月31日下午五点前我必须交出冬季草莓水培EC值标定表，目前卡在硝酸钙原料化验单尚未回传。", "2026-12-27T09:50:00+08:00"),
        note("m8_s44_n015", "水培回流管路臭氧消毒改造已经在12月15日完工验收。", "2026-12-15T17:00:00+08:00"),
        note("m8_s44_n016", "任飞原定购置便携式叶绿素速测仪，因共用中心大型光谱仪已放弃不买了。", "2026-12-14T11:30:00+08:00"),
        note("m8_s44_n017", "任飞需在2027年1月11日下午四点前整理完大棚顶窗电机维保档案，现在等售后补发减速箱齿轮图纸。", "2026-12-28T14:30:00+08:00"),
        note("m8_s44_n018", "或许明年夏天去临沂观摩新建气雾栽培基地，目前行程还没定案。", "2026-12-20T15:10:00+08:00"),
        note("m8_s44_n019", "旧营养液配比室挂锁号3917，已经拆换废弃。", "2025-03-10T10:00:00+08:00", forgotten=True),
        note("m8_s44_n020", "维修台左侧工具箱放着一台松下直驱黑胶唱机机身，购入价和降压变压器型号没有记录。", "2026-06-02T14:00:00+08:00"),
        note("m8_s44_n021", "旧版2024通用水培母液对外报价每升十八元已废止作废。", "2025-05-12T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}
    e1 = ev_exact(nm, "m8_s44_n001", "2020年4月我在潍坊奎文区常住")
    e2 = ev_exact(nm, "m8_s44_n002", "2024年8月我搬到威海环翠区定居")
    e3 = ev_exact(nm, "m8_s44_n003", "2021年3月我入职齐鲁设施农业中心担任灌溉助理")
    e4 = ev_exact(nm, "m8_s44_n004", "2024年9月起我加入胶东无土栽培试验站担任营养液配方师")
    e5 = ev_exact(nm, "m8_s44_n005", "2021年5月时我业余沉迷夜间台球斯诺克")
    e6 = ev_exact(nm, "m8_s44_n006", "2025年2月起我改玩海边风筝冲浪，不过风力不足三级时改练桨板静水巡航")

    memories = [
        mem("m8_s44_m001", "semantic", "当前居住地：威海环翠区", "我目前常住在威海环翠区",
            {"subject": "user", "predicate": "residence", "value": "威海环翠区"}, [e1, e2],
            "2024-08-18T10:20:00+08:00", created_at="2020-04-12T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s44_m002", "semantic", "当前工作单位：胶东无土栽培试验站", "我目前在胶东无土栽培试验站担任营养液配方师",
            {"subject": "user", "predicate": "workplace", "value": "胶东无土栽培试验站", "role": "营养液配方师"}, [e3, e4],
            "2024-09-09T14:00:00+08:00", created_at="2021-03-07T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s44_m003", "preference", "当前运动爱好：海边风筝冲浪", "玩海边风筝冲浪，风力不足三级时改练桨板静水巡航",
            {"subject": "user", "target": "海边风筝冲浪", "polarity": "positive", "attitude": "喜欢玩",
             "conditions": ["日常户外运动"], "exceptions": ["风力不足三级时改练桨板静水巡航"]}, [e5, e6],
            "2025-02-23T15:30:00+08:00", created_at="2021-05-15T21:00:00+08:00", key="user:pref:sport", version=2),
        mem("m8_s44_m004", "episodic", "日照设施园艺博览会出差三天", "2026-09-10短期出差赴日照参加设施园艺博览会三天，带回六套滴箭灌溉样品",
            {"subject": "user", "event_summary": "参加设施园艺博览会", "location": "日照", "outcome": "带回六套滴箭灌溉样品"},
            [ev_exact(nm, "m8_s44_n007", "2026年9月10日我短期出差赴日照参加设施园艺博览会三天，带回六套滴箭灌溉样品")],
            "2026-09-10T18:00:00+08:00", key="ep:rizhao_expo"),
        mem("m8_s44_m005", "semantic", "北窗台多肉玉露", "家里北窗台种了三盆多肉玉露",
            {"subject": "user", "predicate": "plants", "value": "三盆多肉玉露"},
            [ev_exact(nm, "m8_s44_n008", "家里北窗台种了三盆多肉玉露")], "2025-11-04T10:00:00+08:00", key="user:plants"),
        mem("m8_s44_m006", "semantic", "二级农艺师职称证书", "我持有二级农艺师职称证书",
            {"subject": "user", "predicate": "certificate", "value": "二级农艺师职称证书"},
            [ev_exact(nm, "m8_s44_n009", "考取并持有二级农艺师职称证书")], "2025-07-11T11:30:00+08:00", key="user:cert"),
        mem("m8_s44_m007", "semantic", "贺阳居住地与职务", "贺阳常住淄博张店区，是负责大棚环境闭环控制的温室自控工程师",
            {"subject": "贺阳", "predicate": "residence", "value": "淄博张店区", "role": "温室自控工程师"},
            [ev_exact(nm, "m8_s44_n010", "温室自控工程师贺阳常住淄博张店区，负责大棚环境闭环控制")], "2026-01-08T10:00:00+08:00", key="heyang:profile"),
        mem("m8_s44_m008", "preference", "贺阳大棚补光方案偏好", "贺阳调控大棚补光偏好红蓝双波段LED，育苗期改用全光谱柔和白光",
            {"subject": "贺阳", "target": "红蓝双波段LED", "polarity": "positive", "attitude": "偏好",
             "conditions": ["调控大棚补光时"], "exceptions": ["育苗期改用全光谱柔和白光"]},
            [ev_exact(nm, "m8_s44_n011", "贺阳调控大棚补光偏好红蓝双波段LED，但育苗期改用全光谱柔和白光")], "2026-01-09T14:40:00+08:00", key="heyang:pref:led"),
        mem("m8_s44_m009", "semantic", "贺阳明居住地与职务", "贺阳明常住东营东营区，是专修古董直驱唱盘的黑胶唱机技师",
            {"subject": "贺阳明", "predicate": "residence", "value": "东营东营区", "role": "黑胶唱机技师（古董直驱唱盘）"},
            [ev_exact(nm, "m8_s44_n012", "黑胶唱机技师贺阳明常住东营东营区，专修古董直驱唱盘")], "2026-02-03T13:00:00+08:00", key="heyangming:profile"),
        mem("m8_s44_m010", "preference", "贺阳明唱盘调校偏好", "贺阳明调校直驱唱盘偏好频闪测速盘配针压计，遇老式皮带盘须先换硅胶传动带",
            {"subject": "贺阳明", "target": "频闪测速盘配针压计", "polarity": "positive", "attitude": "偏好",
             "conditions": ["调校直驱唱盘时"], "exceptions": ["遇老式皮带盘必须先更换硅胶传动带"]},
            [ev_exact(nm, "m8_s44_n013", "贺阳明调校直驱唱盘偏好频闪测速盘配针压计，但遇老式皮带盘必须先更换硅胶传动带")], "2026-02-04T16:20:00+08:00", key="heyangming:pref:vinyl"),
        mem("m8_s44_m011", "task", "提交草莓水培EC值标定表", "12月31日17:00前交出冬季草莓水培EC值标定表，阻塞项为硝酸钙原料化验单尚未回传",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T17:00:00+08:00", "due_expression": "12月31日下午五点",
             "blockers": ["硝酸钙原料化验单尚未回传"]},
            [ev_exact(nm, "m8_s44_n014", "12月31日下午五点前我必须交出冬季草莓水培EC值标定表，目前卡在硝酸钙原料化验单尚未回传")],
            "2026-12-27T09:50:00+08:00", key="task:strawberry_ec"),
        mem("m8_s44_m012", "task", "水培回流管路臭氧消毒改造", "水培回流管路臭氧消毒改造已完工验收",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s44_n015", "水培回流管路臭氧消毒改造已经在12月15日完工验收")], "2026-12-15T17:00:00+08:00", key="task:ozone_pipe"),
        mem("m8_s44_m013", "task", "购置便携式叶绿素速测仪", "任飞原定购置便携式叶绿素速测仪因共用中心光谱仪已放弃",
            {"assignee": "任飞", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s44_n016", "任飞原定购置便携式叶绿素速测仪，因共用中心大型光谱仪已放弃不买了")], "2026-12-14T11:30:00+08:00", key="task:chlorophyll_meter"),
        mem("m8_s44_m014", "task", "整理大棚顶窗电机维保档案", "任飞需在2027-01-11 16:00前整理完大棚顶窗电机维保档案，等售后补发减速箱齿轮图纸",
            {"assignee": "任飞", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-11T16:00:00+08:00", "due_expression": "2027年1月11日下午四点",
             "blockers": ["等售后补发减速箱齿轮图纸"]},
            [ev_exact(nm, "m8_s44_n017", "任飞需在2027年1月11日下午四点前整理完大棚顶窗电机维保档案，现在等售后补发减速箱齿轮图纸")],
            "2026-12-28T14:30:00+08:00", key="task:roof_motor"),
        mem("m8_s44_m015", "semantic", "待定临沂气雾栽培基地观摩", "或许明年夏天去临沂观摩新建气雾栽培基地（未定案）",
            {"subject": "user", "predicate": "travel_plan", "value": "临沂气雾栽培基地"},
            [ev_exact(nm, "m8_s44_n018", "或许明年夏天去临沂观摩新建气雾栽培基地，目前行程还没定案")], "2026-12-20T15:10:00+08:00", key="user:linyi_plan", akind="uncertain"),
        mem("m8_s44_m016", "semantic", "旧营养液配比室挂锁号", "旧营养液配比室挂锁号3917",
            {"subject": "user", "predicate": "padlock_no", "value": "3917"},
            [ev_exact(nm, "m8_s44_n019", "旧营养液配比室挂锁号3917")], "2025-03-10T10:00:00+08:00", key="user:old_padlock"),
        mem("m8_s44_m017", "semantic", "松下直驱黑胶唱机存放位置", "松下直驱黑胶唱机机身存放在维修台左侧工具箱",
            {"subject": "user", "predicate": "turntable_location", "value": "维修台左侧工具箱"},
            [ev_exact(nm, "m8_s44_n020", "维修台左侧工具箱放着一台松下直驱黑胶唱机机身")], "2026-06-02T14:00:00+08:00", key="user:turntable_loc"),
        mem("m8_s44_m018", "semantic", "废止旧版水培母液报价", "旧版2024通用水培母液对外报价每升十八元（已废止）",
            {"subject": "user", "predicate": "nutrient_price", "value": "每升十八元"},
            [ev_exact(nm, "m8_s44_n021", "旧版2024通用水培母液对外报价每升十八元已废止作废")], "2025-05-12T09:00:00+08:00",
            key="user:old_nutrient_price", status="invalidated"),
    ]

    versions = [
        ver("m8_s44_m001", 1, "当前居住地：潍坊奎文区", "2020年在潍坊奎文区常住", {"subject": "user", "predicate": "residence", "value": "潍坊奎文区"}, [e1], "2020-04-12T09:00:00+08:00", "created"),
        ver("m8_s44_m001", 2, "当前居住地：威海环翠区", "目前常住在威海环翠区", {"subject": "user", "predicate": "residence", "value": "威海环翠区"}, [e1, e2], "2024-08-18T10:20:00+08:00", "moved"),
        ver("m8_s44_m002", 1, "当前工作单位：齐鲁设施农业中心", "2021年在齐鲁设施农业中心担任灌溉助理", {"subject": "user", "predicate": "workplace", "value": "齐鲁设施农业中心", "role": "灌溉助理"}, [e3], "2021-03-07T09:30:00+08:00", "created"),
        ver("m8_s44_m002", 2, "当前工作单位：胶东无土栽培试验站", "目前在胶东无土栽培试验站担任营养液配方师", {"subject": "user", "predicate": "workplace", "value": "胶东无土栽培试验站", "role": "营养液配方师"}, [e3, e4], "2024-09-09T14:00:00+08:00", "job_change"),
        ver("m8_s44_m003", 1, "运动爱好：夜间台球斯诺克", "2021年业余沉迷夜间台球斯诺克", {"subject": "user", "target": "夜间台球斯诺克", "polarity": "positive", "attitude": "沉迷"}, [e5], "2021-05-15T21:00:00+08:00", "created"),
        ver("m8_s44_m003", 2, "当前运动爱好：海边风筝冲浪", "玩海边风筝冲浪，风力不足三级时改练桨板静水巡航",
            {"subject": "user", "target": "海边风筝冲浪", "polarity": "positive", "attitude": "喜欢玩", "conditions": ["日常户外运动"], "exceptions": ["风力不足三级时改练桨板静水巡航"]}, [e5, e6], "2025-02-23T15:30:00+08:00", "sport_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}

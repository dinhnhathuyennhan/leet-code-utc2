"""Generate the checked-in Apache JMeter plans for ChamCode's critical APIs."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from collections.abc import Callable


OUT = Path(__file__).resolve().parent


def add(parent: ET.Element, tag: str, attrs: dict[str, str] | None = None) -> tuple[ET.Element, ET.Element]:
    node = ET.SubElement(parent, tag, attrs or {})
    tree = ET.SubElement(parent, "hashTree")
    return node, tree


def string(parent: ET.Element, name: str, value: str) -> None:
    ET.SubElement(parent, "stringProp", {"name": name}).text = value


def prop(parent: ET.Element, tag: str, name: str, value: str) -> None:
    ET.SubElement(parent, tag, {"name": name}).text = value


def argument(parent: ET.Element, name: str, value: str) -> None:
    arg = ET.SubElement(parent, "elementProp", {"name": name, "elementType": "HTTPArgument"})
    prop(arg, "boolProp", "HTTPArgument.always_encode", "false")
    string(arg, "Argument.value", value)
    string(arg, "Argument.metadata", "=")
    prop(arg, "boolProp", "HTTPArgument.use_equals", "true")
    string(arg, "Argument.name", "")


def add_header_manager(parent: ET.Element, headers: list[tuple[str, str]]) -> None:
    manager, _ = add(parent, "HeaderManager", {"guiclass": "HeaderPanel", "testclass": "HeaderManager", "testname": "HTTP headers", "enabled": "true"})
    coll = ET.SubElement(manager, "collectionProp", {"name": "HeaderManager.headers"})
    for i, (name, value) in enumerate(headers):
        item = ET.SubElement(coll, "elementProp", {"name": f"header-{i}", "elementType": "Header"})
        string(item, "Header.name", name)
        string(item, "Header.value", value)
        string(item, "Header.description", "")


def add_assertion(parent: ET.Element, status: int) -> None:
    assertion, _ = add(parent, "ResponseAssertion", {"guiclass": "AssertionGui", "testclass": "ResponseAssertion", "testname": f"HTTP {status} assertion", "enabled": "true"})
    prop(assertion, "collectionProp", "Asserion.test_strings", "")
    strings = assertion.find("collectionProp")
    assert strings is not None
    ET.SubElement(strings, "stringProp", {"name": "status-code"}).text = str(status)
    string(assertion, "Assertion.test_field", "Assertion.response_code")
    prop(assertion, "boolProp", "Assertion.assume_success", "false")
    prop(assertion, "intProp", "Assertion.test_type", "8")


def add_json_extractor(parent: ET.Element, var: str, path: str, default: str = "NOT_EXTRACTED") -> None:
    extractor, _ = add(parent, "JSONPostProcessor", {"guiclass": "JSONPostProcessorGui", "testclass": "JSONPostProcessor", "testname": f"Extract {var}", "enabled": "true"})
    string(extractor, "JSONPostProcessor.referenceNames", var)
    string(extractor, "JSONPostProcessor.jsonPathExprs", path)
    string(extractor, "JSONPostProcessor.match_numbers", "1")
    string(extractor, "JSONPostProcessor.defaultValues", default)
    string(extractor, "JSONPostProcessor.compute_concat", "false")


def add_http(parent: ET.Element, name: str, path: str, method: str = "GET", body: str | None = None,
             status: int = 200, auth: bool = True, extract: tuple[str, str] | None = None) -> ET.Element:
    sampler, tree = add(parent, "HTTPSamplerProxy", {"guiclass": "HttpTestSampleGui", "testclass": "HTTPSamplerProxy", "testname": name, "enabled": "true"})
    string(sampler, "HTTPSampler.domain", "${__P(host,localhost)}")
    string(sampler, "HTTPSampler.port", "${__P(port,8000)}")
    string(sampler, "HTTPSampler.protocol", "${__P(protocol,http)}")
    string(sampler, "HTTPSampler.contentEncoding", "UTF-8")
    string(sampler, "HTTPSampler.path", path)
    string(sampler, "HTTPSampler.method", method)
    prop(sampler, "boolProp", "HTTPSampler.follow_redirects", "true")
    prop(sampler, "boolProp", "HTTPSampler.auto_redirects", "false")
    prop(sampler, "boolProp", "HTTPSampler.use_keepalive", "true")
    prop(sampler, "boolProp", "HTTPSampler.DO_MULTIPART_POST", "false")
    prop(sampler, "boolProp", "HTTPSampler.postBodyRaw", "true" if body is not None else "false")
    string(sampler, "HTTPSampler.connect_timeout", "${__P(connect_timeout_ms,5000)}")
    string(sampler, "HTTPSampler.response_timeout", "${__P(response_timeout_ms,30000)}")
    args = ET.SubElement(sampler, "elementProp", {"name": "HTTPsampler.Arguments", "elementType": "Arguments", "guiclass": "HTTPArgumentsPanel", "testclass": "Arguments", "testname": "User Defined Variables", "enabled": "true"})
    coll = ET.SubElement(args, "collectionProp", {"name": "Arguments.arguments"})
    if body is not None:
        argument(coll, "body", body)
    headers = [("Accept", "application/json")]
    if body is not None:
        headers.append(("Content-Type", "application/json"))
    if auth:
        headers.append(("Authorization", "Bearer ${access_token}"))
    add_header_manager(tree, headers)
    add_assertion(tree, status)
    if extract:
        add_json_extractor(tree, *extract)
    return sampler


def build_plan(filename: str, title: str, auth_role: str | None, content: Callable[[ET.Element], None]) -> None:
    root = ET.Element("jmeterTestPlan", {"version": "1.2", "properties": "5.0", "jmeter": "5.6.3"})
    root_tree = ET.SubElement(root, "hashTree")
    plan, plan_tree = add(root_tree, "TestPlan", {"guiclass": "TestPlanGui", "testclass": "TestPlan", "testname": title, "enabled": "true"})
    string(plan, "TestPlan.comments", "Generated by tools/jmeter/generate_plans.py. Defaults are intentionally low; see README.md.")
    prop(plan, "boolProp", "TestPlan.functional_mode", "false")
    prop(plan, "boolProp", "TestPlan.serialize_threadgroups", "false")
    vars_prop = ET.SubElement(plan, "elementProp", {"name": "TestPlan.user_defined_variables", "elementType": "Arguments", "guiclass": "ArgumentsPanel", "testclass": "Arguments", "testname": "User Defined Variables", "enabled": "true"})
    ET.SubElement(vars_prop, "collectionProp", {"name": "Arguments.arguments"})

    group, group_tree = add(plan_tree, "ThreadGroup", {"guiclass": "ThreadGroupGui", "testclass": "ThreadGroup", "testname": "Virtual users", "enabled": "true"})
    string(group, "ThreadGroup.on_sample_error", "continue")
    loop = ET.SubElement(group, "elementProp", {"name": "ThreadGroup.main_controller", "elementType": "LoopController", "guiclass": "LoopControlPanel", "testclass": "LoopController", "testname": "Loop Controller", "enabled": "true"})
    prop(loop, "boolProp", "LoopController.continue_forever", "false")
    string(loop, "LoopController.loops", "${__P(loops,1)}")
    string(group, "ThreadGroup.num_threads", "${__P(threads,1)}")
    string(group, "ThreadGroup.ramp_time", "${__P(ramp,1)}")
    prop(group, "boolProp", "ThreadGroup.scheduler", "false")
    string(group, "ThreadGroup.duration", "")
    string(group, "ThreadGroup.delay", "")
    prop(group, "boolProp", "ThreadGroup.same_user_on_next_iteration", "true")

    if auth_role:
        once, once_tree = add(group_tree, "OnceOnlyController", {"guiclass": "OnceOnlyControllerGui", "testclass": "OnceOnlyController", "testname": "Authenticate once per virtual user", "enabled": "true"})
        _ = once
        email_prop = "student_email" if auth_role == "student" else "teacher_email"
        pass_prop = "student_password" if auth_role == "student" else "teacher_password"
        add_http(once_tree, "Login", "/auth/login", "POST",
                 f'{{"email":"${{__P({email_prop},SET_IN_USER_PROPERTIES)}}","password":"${{__P({pass_prop},SET_IN_USER_PROPERTIES)}}"}}',
                 200, False, ("access_token", "$.access_token"))

    content(group_tree)
    ET.indent(root, space="  ")
    OUT.joinpath(filename).write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))


def plan_read() -> None:
    def content(tree: ET.Element) -> None:
        add_http(tree, "API health", "/", auth=False)
        add_http(tree, "Student course list", "/courses")
        add_http(tree, "Student lesson detail", "/courses/${__P(course_id,SET_IN_USER_PROPERTIES)}/lessons/${__P(lesson_id,1)}")
        add_http(tree, "Student problem detail", "/courses/${__P(course_id,SET_IN_USER_PROPERTIES)}/lessons/${__P(lesson_id,1)}/problems/${__P(problem_id,SET_IN_USER_PROPERTIES)}")
        add_http(tree, "Student submission history", "/submissions/mine")
    build_plan("student-read-path.jmx", "Student read path: health, courses, lesson, problem, submissions", "student", content)


def plan_teacher() -> None:
    def content(tree: ET.Element) -> None:
        add_http(tree, "Teacher course list", "/courses")
        add_http(tree, "Teacher pending submission queue", "/submissions/pending?filter=all&limit=${__P(pending_limit,100)}")
    build_plan("teacher-queue-read.jmx", "Teacher read path: courses and pending submission queue", "teacher", content)


def plan_run() -> None:
    def content(tree: ET.Element) -> None:
        body = '{"language":"python","code":"class Solution:\\n    def twoSum(self, nums, target):\\n        return []"}'
        add_http(tree, "Run code (synchronous Judge0 path)", "/courses/${__P(course_id,SET_IN_USER_PROPERTIES)}/lessons/${__P(lesson_id,1)}/problems/${__P(problem_id,SET_IN_USER_PROPERTIES)}/run", "POST", body)
    build_plan("code-run.jmx", "Student code run: API plus synchronous Judge0 execution", "student", content)


def plan_submit() -> None:
    def content(tree: ET.Element) -> None:
        reset, reset_tree = add(tree, "JSR223Sampler", {"guiclass": "TestBeanGUI", "testclass": "JSR223Sampler", "testname": "Reset poll state", "enabled": "true"})
        string(reset, "cacheKey", "true")
        string(reset, "filename", "")
        string(reset, "parameters", "")
        string(reset, "script", "vars.put('submission_status', 'pending'); vars.put('poll_count', '0')")
        string(reset, "scriptLanguage", "groovy")
        _ = reset
        body = '{"language":"python","code":"class Solution:\\n    def twoSum(self, nums, target):\\n        return []"}'
        add_http(tree, "Submit solution (async grading queue)", "/courses/${__P(course_id,SET_IN_USER_PROPERTIES)}/lessons/${__P(lesson_id,1)}/problems/${__P(problem_id,SET_IN_USER_PROPERTIES)}/submissions", "POST", body, 202, True, ("submission_id", "$.submission_id"))

        terminal = " || ".join(
            f"vars.get('submission_status') == '{status}'"
            for status in ("accepted", "wrong_answer", "compile_error", "runtime_error", "time_limit_exceeded", "internal_error")
        )
        condition = "${__groovy(vars.get('poll_count').toInteger() < Integer.parseInt(props.get('max_polls') ?: '60') && !(" + terminal + "))}"
        while_node, while_tree = add(tree, "WhileController", {"guiclass": "WhileControllerGui", "testclass": "WhileController", "testname": "Poll until grading is terminal (bounded)", "enabled": "true"})
        string(while_node, "WhileController.condition", condition)
        poll, poll_tree = add(while_tree, "HTTPSamplerProxy", {"guiclass": "HttpTestSampleGui", "testclass": "HTTPSamplerProxy", "testname": "Poll submission result", "enabled": "true"})
        string(poll, "HTTPSampler.domain", "${__P(host,localhost)}")
        string(poll, "HTTPSampler.port", "${__P(port,8000)}")
        string(poll, "HTTPSampler.protocol", "${__P(protocol,http)}")
        string(poll, "HTTPSampler.contentEncoding", "UTF-8")
        string(poll, "HTTPSampler.path", "/submissions/${submission_id}/result")
        string(poll, "HTTPSampler.method", "GET")
        prop(poll, "boolProp", "HTTPSampler.follow_redirects", "true")
        prop(poll, "boolProp", "HTTPSampler.auto_redirects", "false")
        prop(poll, "boolProp", "HTTPSampler.use_keepalive", "true")
        prop(poll, "boolProp", "HTTPSampler.DO_MULTIPART_POST", "false")
        prop(poll, "boolProp", "HTTPSampler.postBodyRaw", "false")
        string(poll, "HTTPSampler.connect_timeout", "${__P(connect_timeout_ms,5000)}")
        string(poll, "HTTPSampler.response_timeout", "${__P(response_timeout_ms,30000)}")
        args = ET.SubElement(poll, "elementProp", {"name": "HTTPsampler.Arguments", "elementType": "Arguments", "guiclass": "HTTPArgumentsPanel", "testclass": "Arguments", "testname": "User Defined Variables", "enabled": "true"})
        ET.SubElement(args, "collectionProp", {"name": "Arguments.arguments"})
        add_header_manager(poll_tree, [("Accept", "application/json"), ("Authorization", "Bearer ${access_token}")])
        add_assertion(poll_tree, 200)
        add_json_extractor(poll_tree, "submission_status", "$.status", "pending")
        string_timer, _ = add(poll_tree, "ConstantTimer", {"guiclass": "ConstantTimerGui", "testclass": "ConstantTimer", "testname": "Poll interval", "enabled": "true"})
        string_timer_prop = ET.SubElement(string_timer, "stringProp", {"name": "ConstantTimer.delay"})
        string_timer_prop.text = "${__P(poll_interval_ms,1000)}"

        counter, counter_tree = add(while_tree, "JSR223Sampler", {"guiclass": "TestBeanGUI", "testclass": "JSR223Sampler", "testname": "Increment poll counter", "enabled": "true"})
        string(counter, "cacheKey", "true")
        string(counter, "filename", "")
        string(counter, "parameters", "")
        string(counter, "script", "vars.put('poll_count', (vars.get('poll_count').toInteger() + 1).toString())")
        string(counter, "scriptLanguage", "groovy")
        _ = counter_tree

        verify, _ = add(tree, "JSR223Sampler", {"guiclass": "TestBeanGUI", "testclass": "JSR223Sampler", "testname": "Fail if grading did not finish within poll limit", "enabled": "true"})
        string(verify, "cacheKey", "true")
        string(verify, "filename", "")
        string(verify, "parameters", "")
        verify_script = (
            "def terminalStatuses = ['accepted', 'wrong_answer', 'compile_error', 'runtime_error', 'time_limit_exceeded', 'internal_error']; "
            "if (!terminalStatuses.contains(vars.get('submission_status'))) { "
            "SampleResult.setSuccessful(false); SampleResult.setResponseMessage('Grading did not reach a terminal status before max_polls'); }"
        )
        string(verify, "script", verify_script)
        string(verify, "scriptLanguage", "groovy")

    build_plan("submit-and-poll.jmx", "Student submit and poll: async grading queue and result reads", "student", content)


def plan_auth() -> None:
    def content(tree: ET.Element) -> None:
        add_http(tree, "Login (password hashing and token issuance)", "/auth/login", "POST",
                 '{"email":"${__P(student_email,SET_IN_USER_PROPERTIES)}","password":"${__P(student_password,SET_IN_USER_PROPERTIES)}"}',
                 200, False, ("access_token", "$.access_token"))
    build_plan("auth-login.jmx", "Authentication login endpoint", None, content)


def main() -> None:
    plans = [plan_auth, plan_read, plan_teacher, plan_run, plan_submit]
    for plan in plans:
        plan()
    print(f"Generated {len(plans)} JMeter plans in {OUT}")


if __name__ == "__main__":
    main()

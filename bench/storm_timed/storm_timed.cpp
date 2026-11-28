// storm-timed: phase-timed twin of `storm-dft ... --bdd` (Storm 2.0.0), for benchmarking only.
//
// It runs the same code path as the storm-dft CLI for the BDD route (src/storm-dft-cli/storm-dft.cpp ->
// storm::dft::api::analyzeDFTBdd in src/storm-dft/api/analysis.cpp), calling Storm's public API step by step
// so that each step can be clocked with std::chrono::steady_clock:
//   storm::cli::process(...) with the CLI's own settings modules  -> same option parsing, log level, precision
//   loadDFTGalileoFile / isWellFormed / hasPotentialModelingIssues / applyTransformations / computeBEFailureBounds
//   SylvanBddManager(env.core())  -> Lace + Sylvan initialisation (--sylvan:threads, --sylvan:maxmem)
//   SFTBDDPropertyFormulaAdapter  -> SftToBddTransformator (one BDD variable per BE, in DFT BE order) + SFTBDDChecker
//   transformator->transformTopLevel() -> BDD of the top event (what the checker's first query triggers anyway)
//   checker->getProbability(ies)AtTime..., checker->getAll<Measure>sAtTime... -> evaluation / importance
// Output lines are printed exactly as storm-dft prints them; one extra JSON line with the phase times follows.
// Storm (GPL-3.0) is only called, not copied; this driver is a separate measurement tool.
// Supported: -dft FILE --bdd with --timebound / --timepoints / --chunksize / --importance / --relevantevents /
// --variableordering / --show-dft-stats. Anything else storm-dft would do on top (MTTF, MCS, dot export, --prop,
// modularisation, GSPN, SMT export, Markov analysis) is rejected instead of silently skipped.
// STORM_TIMED_TRACE=1 also prints each phase end to stderr (to see which phase a timeout interrupted).

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <sys/resource.h>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include "storm-cli-utilities/cli.h"
#include "storm-dft-cli/settings/modules/DftGspnSettings.h"
#include "storm-dft-cli/settings/modules/DftIOSettings.h"
#include "storm-dft-cli/settings/modules/FaultTreeSettings.h"
#include "storm-dft/adapters/SFTBDDPropertyFormulaAdapter.h"
#include "storm-dft/api/storm-dft.h"
#include "storm-dft/environment/AnalysisEnvironment.h"
#include "storm-dft/environment/DftEnvironment.h"
#include "storm-dft/environment/ModelBuilderEnvironment.h"
#include "storm-dft/environment/TransformationEnvironment.h"
#include "storm-dft/modelchecker/SFTBDDChecker.h"
#include "storm-dft/parser/BEOrderParser.h"
#include "storm-dft/settings/DftSettings.h"
#include "storm-dft/storage/SylvanBddManager.h"
#include "storm/exceptions/NotSupportedException.h"
#include "storm/exceptions/UnmetRequirementException.h"
#include "storm/settings/EnvironmentBuilder.h"
#include "storm/settings/SettingsManager.h"
#include "storm/settings/modules/GeneralSettings.h"
#include "storm/settings/modules/IOSettings.h"
#include "storm/settings/modules/TransformationSettings.h"
#include "storm/utility/macros.h"

namespace {

using Clock = std::chrono::steady_clock;
Clock::time_point gStart, gLast;
double gLastSys = 0;
struct Phase {
    std::string name;
    double wall, sys;
};
std::vector<Phase> gPhases;  // in first-seen order
size_t gEvalCalls = 0;
bool const gTrace = std::getenv("STORM_TIMED_TRACE") != nullptr;  // phase ends on stderr (to see where a timeout hit)

double sysSeconds() {  // kernel CPU time of this process (page faults of Sylvan's tables show up here)
    rusage ru{};
    getrusage(RUSAGE_SELF, &ru);
    return ru.ru_stime.tv_sec + 1e-6 * ru.ru_stime.tv_usec;
}

// Charges the time since the previous lap to `name`. Laps are contiguous, so the phases add up to the total.
void lap(std::string const& name) {
    auto const now = Clock::now();
    double const d = std::chrono::duration<double>(now - gLast).count();
    double const sys = sysSeconds();
    double const dSys = sys - gLastSys;
    gLast = now;
    gLastSys = sys;
    if (gTrace) {
        std::fprintf(stderr, "[storm-timed] %s +%.6f s (at %.6f s)\n", name.c_str(), d, std::chrono::duration<double>(now - gStart).count());
    }
    for (auto& p : gPhases) {
        if (p.name == name) {
            p.wall += d;
            p.sys += dSys;
            return;
        }
    }
    gPhases.push_back({name, d, dSys});
}

// Same as createDftEnvironmentFromSettings() in storm-dft.cpp.
storm::dft::DftEnvironment createDftEnvironmentFromSettings() {
    storm::dft::DftEnvironment dftEnv;
    dftEnv.core() = storm::settings::EnvironmentBuilder::buildEnvironment();
    auto const& ftSettings = storm::settings::getModule<storm::dft::settings::modules::FaultTreeSettings>();
    auto const& transformationSettings = storm::settings::getModule<storm::settings::modules::TransformationSettings>();

    auto& analysis = dftEnv.analysis();
    analysis.setUseModularisation(ftSettings.useModularisation());
#ifdef STORM_HAVE_SMT_SOLVER
    analysis.setSolveWithSMT(ftSettings.solveWithSMT());
#else
    analysis.setSolveWithSMT(false);
#endif
    analysis.setChunksize(ftSettings.getChunksize());
    analysis.setMttfPrecision(ftSettings.getMttfPrecision());
    analysis.setMttfStepsize(ftSettings.getMttfStepsize());
    analysis.setMttfAlgorithm(ftSettings.getMttfAlgorithm());
    if (ftSettings.isApproximationErrorSet()) {
        analysis.setApproximationError(ftSettings.getApproximationError());
    }
    analysis.setApproximationHeuristic(ftSettings.getApproximationHeuristic());

    auto& modelBuilder = dftEnv.modelBuilder();
    modelBuilder.setUseSymmetryReduction(ftSettings.useSymmetryReduction());
    modelBuilder.setAllowDCForRelevantEvents(ftSettings.isAllowDCForRelevantEvents());
    modelBuilder.setAddLabelsClaiming(ftSettings.isAddLabelsClaiming());
    if (ftSettings.isMaxDepthSet()) {
        modelBuilder.setMaxDepth(ftSettings.getMaxDepth());
    }
    modelBuilder.setTakeFirstDependency(ftSettings.isTakeFirstDependency());
    modelBuilder.setUniqueFailedBE(ftSettings.isUniqueFailedBE());

    auto& transformation = dftEnv.transformation();
    transformation.setUseBisimulation(storm::settings::getModule<storm::settings::modules::GeneralSettings>().isBisimulationSet());
    transformation.setEliminateChains(transformationSettings.isChainEliminationSet());
    transformation.setLabelBehavior(transformationSettings.getLabelBehavior());
    return dftEnv;
}

void processOptions() {
    using ValueType = double;
    auto const& dftIOSettings = storm::settings::getModule<storm::dft::settings::modules::DftIOSettings>();
    auto const& faultTreeSettings = storm::settings::getModule<storm::dft::settings::modules::FaultTreeSettings>();
    auto const& ioSettings = storm::settings::getModule<storm::settings::modules::IOSettings>();
    auto const& dftGspnSettings = storm::settings::getModule<storm::dft::settings::modules::DftGspnSettings>();
    storm::dft::DftEnvironment const dftEnv = createDftEnvironmentFromSettings();

    STORM_LOG_THROW(dftIOSettings.isAnalyzeWithBdds(), storm::exceptions::NotSupportedException, "storm-timed only mirrors the --bdd route.");
    STORM_LOG_THROW(!dftIOSettings.isExportToJson() && !dftGspnSettings.isTransformToGspn() && !dftIOSettings.isExportToSmt() &&
                        !dftIOSettings.isExportToBddDot() && !dftIOSettings.isMinimalCutSets() && !dftIOSettings.usePropExpectedTime() &&
                        !ioSettings.isPropertySet() && !dftEnv.analysis().isUseModularisation() && !dftEnv.analysis().isSolveWithSMT(),
                    storm::exceptions::NotSupportedException, "Option not mirrored by storm-timed.");
    STORM_LOG_THROW(dftIOSettings.isDftFileSet(), storm::exceptions::NotSupportedException, "storm-timed needs a Galileo file (-dft).");
    lap("init");  // settings registration, option parsing, environment

    // Galileo parsing (incl. building the DFT object, ranks and default BE order)
    std::shared_ptr<storm::dft::storage::DFT<ValueType>> dft = storm::dft::api::loadDFTGalileoFile<ValueType>(dftIOSettings.getDftFilename());
    lap("parse");

    if (dftIOSettings.isShowDftStatisticsSet()) {
        dft->writeStatsToStream(std::cout);
        std::cout << '\n';
        lap("output");
    }

    // Well-formedness and modelling-issue checks
    auto wellFormedResult = storm::dft::api::isWellFormed(*dft, false);
    STORM_LOG_THROW(wellFormedResult.first, storm::exceptions::UnmetRequirementException, "DFT is not well-formed: " << wellFormedResult.second << ".");
    auto modelingIssues = storm::dft::api::hasPotentialModelingIssues(*dft);
    STORM_LOG_WARN_COND(!modelingIssues.first, modelingIssues.second);
    lap("checks");

    bool const useSMT = false;
    uint64_t const solverTimeout = 10;

    // Transformations (unique failed BE if requested, binary FDEPs; copies the DFT)
    dft = storm::dft::api::applyTransformations(*dft, dftEnv.modelBuilder().isUniqueFailedBE(), true, false);
    lap("transform");

    // BE failure bounds (computed by storm-dft unconditionally before any analysis)
    auto bounds = storm::dft::api::computeBEFailureBounds(*dft, useSMT, solverTimeout);
    STORM_LOG_DEBUG("BE failure bounds: lower bound: " << bounds.first << ", upper bound: " << bounds.second << ".");
    (void)bounds;
    lap("bounds");

    // ---- storm-dft.cpp: BDD analysis block ----
    bool const isImportanceMeasureSet{dftIOSettings.isImportanceMeasureSet()};
    bool const probabilityAnalysis{ioSettings.isPropertySet() || !isImportanceMeasureSet};
    size_t const chunksize{dftEnv.analysis().getChunksize()};
    std::vector<double> timepoints{};
    if (dftIOSettings.usePropTimepoints()) {
        timepoints = dftIOSettings.getPropTimepoints();
    }
    if (dftIOSettings.usePropTimebound()) {
        timepoints.push_back(dftIOSettings.getPropTimebound());
    }
    std::vector<std::shared_ptr<storm::logic::Formula const>> const properties;  // --prop rejected above
    std::string importanceMeasureName{""};
    if (isImportanceMeasureSet) {
        importanceMeasureName = dftIOSettings.getImportanceMeasure();
    }
    if (dftIOSettings.isVariableOrderingFileSet()) {
        auto beOrder = storm::dft::parser::BEOrderParser<ValueType>::parseBEOrder(dftIOSettings.getVariableOrderingFilename(), *dft);
        dft->setBEOrder(beOrder);
    }
    auto const additionalRelevantEventNames{faultTreeSettings.getRelevantEvents()};

    // ---- analysis.cpp: analyzeDFTBdd<double> (calculateMttf = calculateMCS = exportToDot = useModularisation = false) ----
    STORM_LOG_THROW(dft->nrDynamicElements() == 0, storm::exceptions::NotSupportedException,
                    "DFT is dynamic. Bdds can only be used on static fault trees. Try modularisation.");
    lap("init");

    // Lace + Sylvan initialisation (node table, operation cache, worker threads)
    auto sylvanBddManager{std::make_shared<storm::dft::storage::SylvanBddManager>(dftEnv.core())};
    lap("sylvan_init");

    sylvanBddManager->execute([&]() {
        storm::dft::utility::RelevantEvents relevantEvents{additionalRelevantEventNames.begin(), additionalRelevantEventNames.end()};
        storm::dft::adapters::SFTBDDPropertyFormulaAdapter adapter{dft, properties, sylvanBddManager, relevantEvents};
        auto checker{adapter.getSFTBDDChecker()};
        lap("bdd_vars");  // SftToBddTransformator: one Sylvan variable per BE (BE order of the DFT), SFTBDDChecker

        // Top-event BDD. In storm-dft the first checker query triggers exactly this call (getTopLevelElementBdd ->
        // transformTopLevel); the result is cached in the transformator, so later queries reuse it.
        checker->getTransformator()->transformTopLevel();
        lap("bdd_build");

        if (probabilityAnalysis) {
            if (chunksize == 1) {
                for (auto const& timebound : timepoints) {
                    auto const probability{checker->getProbabilityAtTimebound(timebound)};
                    ++gEvalCalls;
                    lap("eval");
                    std::cout << "System failure probability at timebound " << timebound << " is " << probability << '\n';
                    lap("output");
                }
            } else {
                auto const probabilities{checker->getProbabilitiesAtTimepoints(timepoints, chunksize)};
                ++gEvalCalls;
                lap("eval");
                for (size_t i{0}; i < timepoints.size(); ++i) {
                    std::cout << "System failure probability at timebound " << timepoints[i] << " is " << probabilities[i] << '\n';
                }
                lap("output");
            }
        }

        if (importanceMeasureName != "" && timepoints.size() == 1) {
            auto const bes{dft->getBasicElements()};
            std::vector<double> values{};
            if (importanceMeasureName == "MIF") {
                values = checker->getAllBirnbaumFactorsAtTimebound(timepoints[0]);
            }
            if (importanceMeasureName == "CIF") {
                values = checker->getAllCIFsAtTimebound(timepoints[0]);
            }
            if (importanceMeasureName == "DIF") {
                values = checker->getAllDIFsAtTimebound(timepoints[0]);
            }
            if (importanceMeasureName == "RAW") {
                values = checker->getAllRAWsAtTimebound(timepoints[0]);
            }
            if (importanceMeasureName == "RRW") {
                values = checker->getAllRRWsAtTimebound(timepoints[0]);
            }
            lap("importance");
            for (size_t i{0}; i < bes.size(); ++i) {
                std::cout << importanceMeasureName << " for the basic event " << bes[i]->name() << " at timebound " << timepoints[0] << " is " << values[i]
                          << '\n';
            }
            lap("output");
        } else if (importanceMeasureName != "") {
            auto const bes{dft->getBasicElements()};
            std::vector<std::vector<double>> values{};
            if (importanceMeasureName == "MIF") {
                values = checker->getAllBirnbaumFactorsAtTimepoints(timepoints, chunksize);
            }
            if (importanceMeasureName == "CIF") {
                values = checker->getAllCIFsAtTimepoints(timepoints, chunksize);
            }
            if (importanceMeasureName == "DIF") {
                values = checker->getAllDIFsAtTimepoints(timepoints, chunksize);
            }
            if (importanceMeasureName == "RAW") {
                values = checker->getAllRAWsAtTimepoints(timepoints, chunksize);
            }
            if (importanceMeasureName == "RRW") {
                values = checker->getAllRRWsAtTimepoints(timepoints, chunksize);
            }
            lap("importance");
            for (size_t i{0}; i < bes.size(); ++i) {
                for (size_t j{0}; j < timepoints.size(); ++j) {
                    std::cout << importanceMeasureName << " for the basic event " << bes[i]->name() << " at timebound " << timepoints[j] << " is "
                              << values[i][j] << '\n';
                }
            }
            lap("output");
        }
    });
    lap("bdd_free");  // adapter, checker, transformator and their BDDs released (end of the lambda, as in storm-dft)

    std::cout.flush();
    lap("output");

    sylvanBddManager.reset();  // last instance: sylvan quitPackage + lace_stop
    dft.reset();
    lap("sylvan_quit");
}

// Same as initializeDftCliSettings() in storm-dft.cpp.
void initializeDftCliSettings(std::string const& name, std::string const& executableName) {
    lap("init");  // storm::utility::setUp() + printHeader()
    storm::dft::settings::initializeDftSettings(name, executableName);
    storm::settings::addModule<storm::dft::settings::modules::DftIOSettings>();
    storm::settings::addModule<storm::dft::settings::modules::FaultTreeSettings>();
    storm::settings::addModule<storm::dft::settings::modules::DftGspnSettings>();
    lap("init");
}

void process() {
    lap("init");  // option parsing, resource limits, log level, output precision
    storm::settings::modules::GeneralSettings const& generalSettings = storm::settings::getModule<storm::settings::modules::GeneralSettings>();
    STORM_LOG_THROW(!generalSettings.isParametricSet() && !generalSettings.isExactSet(), storm::exceptions::NotSupportedException,
                    "BDD analysis is not supported for this data type.");
    processOptions();
}

void printJson() {
    double const total = std::chrono::duration<double>(gLast - gStart).count();
    rusage ru{};
    getrusage(RUSAGE_SELF, &ru);
    std::ostringstream s;
    s << std::setprecision(9) << "{\"phases_s\": {";
    for (size_t i = 0; i < gPhases.size(); ++i) {
        s << (i ? ", " : "") << '"' << gPhases[i].name << "\": " << gPhases[i].wall;
    }
    s << "}, \"total_s\": " << total << ", \"sys_s\": {";  // kernel share of each phase (included in phases_s)
    for (size_t i = 0; i < gPhases.size(); ++i) {
        s << (i ? ", " : "") << '"' << gPhases[i].name << "\": " << gPhases[i].sys;
    }
    s << "}, \"eval_calls\": " << gEvalCalls << ", \"maxrss_mb\": " << ru.ru_maxrss / 1024 << "}\n";
    std::cout << s.str() << std::flush;
}

}  // namespace

int main(const int argc, const char** argv) {
    gStart = gLast = Clock::now();
    gLastSys = sysSeconds();
    int rc;
    try {
        rc = storm::cli::process("Storm-dft", "storm-dft", initializeDftCliSettings, process, argc, argv);
    } catch (storm::exceptions::BaseException const& exception) {
        STORM_LOG_ERROR("An exception caused Storm-DFT to terminate. The message of the exception is: " << exception.what());
        return 1;
    } catch (std::exception const& exception) {
        STORM_LOG_ERROR("An unexpected exception occurred and caused Storm-DFT to terminate. The message of this exception is: " << exception.what());
        return 2;
    }
    lap("cleanup");  // -tm statistics (if requested) + storm::utility::cleanUp()
    if (rc == 0) {
        printJson();
    }
    return rc;
}
